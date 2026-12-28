"""D-Scan Soft: scan evidence adjusts confidence without hard candidate rejection."""

from __future__ import annotations

from typing import Dict, List

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm, switching_margin


class ConnectWiseSoftScanAlgorithm(ConnectWiseAlgorithm):
    """
    Algorithm D with scan evidence used as a soft confidence adjustment.

    Unlike the original D-Scan, no candidate is rejected solely because
    its scan-evidence score is below a fixed threshold.
    """

    def __init__(
        self,
        history=None,
        params=None,
        name: str = "D-Scan Soft",
    ):
        super().__init__(
            history=history,
            params=params,
            name=name,
        )

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        pending_before = self._pending

        original = super().decide(view, now_s)
        available = view.available_entries()

        if not available:
            return Decision(
                self.name,
                original.current_network,
                original.selected_network,
                original.switch_recommended,
                original.reason,
                original.values,
            )

        values = dict(original.values)

        # If disconnected, retain D's QoS-based selection.
        # Scan evidence is only a tie-breaker, not an eligibility gate.
        if not view.current_is_usable():
            self._pending = None

            q_prior = self.history.prior(
                now_s,
                self.params.prior_default,
            )

            estimates = {
                entry.network_id: self.history.estimate(
                    entry.network_id,
                    now_s,
                    self.params.tau_s,
                    self.params.n0,
                    q_prior,
                )
                for entry in available
            }

            evidence = {
                entry.network_id: view.scan_evidence.get(
                    entry.network_id, 0.0
                )
                for entry in available
            }

            best = sorted(
                available,
                key=lambda entry: (
                    -estimates[entry.network_id].q_hat,
                    -evidence[entry.network_id],
                    -entry.rssi_dbm,
                    entry.network_id,
                ),
            )[0]

            values["scan_evidence"] = evidence
            values["q_hat_selected"] = estimates[best.network_id].q_hat
            values["selected_scan_evidence"] = evidence[best.network_id]

            return Decision(
                self.name,
                view.current_network_id,
                best.network_id,
                True,
                (
                    "Joining the candidate with the highest age-decayed "
                    "QoS estimate; scan evidence is used as a tie-breaker."
                ),
                values,
            )

        # If the current connection has no live measurement, preserve D's
        # original behaviour because its current QoS cannot be evaluated.
        if view.live is None:
            self._pending = None

            return Decision(
                self.name,
                original.current_network,
                original.selected_network,
                original.switch_recommended,
                original.reason,
                values,
            )

        # Use D's candidate estimates, but restore persistence state so
        # this variant applies persistence using its own adjusted rule.
        self._pending = pending_before

        rows: List[Dict] = original.values.get("candidates", [])
        eligible = []

        for row in rows:
            network_id = row["network_id"]
            scan_score = view.scan_evidence.get(network_id, 0.0)

            # Scan evidence reduces confidence when scan observations
            # are unreliable. It does not directly change estimated QoS.
            adjusted_confidence = row["confidence"] * scan_score

            adjusted_margin = switching_margin(
                adjusted_confidence,
                self.params,
            )

            adjusted_surplus = row["gain"] - adjusted_margin

            row["scan_evidence"] = scan_score
            row["adjusted_confidence"] = adjusted_confidence
            row["adjusted_margin"] = adjusted_margin
            row["adjusted_surplus"] = adjusted_surplus

            # No hard scan-evidence threshold.
            row["passes_soft_scan"] = row["gain"] >= adjusted_margin

            if row["passes_soft_scan"]:
                eligible.append(row)

        values["candidates"] = rows

        if not eligible:
            self._pending = None

            return Decision(
                self.name,
                original.current_network,
                original.current_network,
                False,
                (
                    "No candidate clears its scan-adjusted switching "
                    "margin; staying on the current network."
                ),
                values,
            )

        best = sorted(
            eligible,
            key=lambda row: (
                -row["adjusted_surplus"],
                -row["rssi_dbm"],
                row["network_id"],
            ),
        )[0]

        streak = (
            self._pending[1] + 1
            if self._pending
            and self._pending[0] == best["network_id"]
            else 1
        )

        values["persistence_streak"] = streak
        values["persistence_cycles"] = self.params.persistence_cycles

        if streak < self.params.persistence_cycles:
            self._pending = (best["network_id"], streak)

            return Decision(
                self.name,
                original.current_network,
                original.current_network,
                False,
                (
                    f"'{best['network_id']}' clears the soft scan-adjusted "
                    f"margin (gain {best['gain']:+.3f} >= "
                    f"{best['adjusted_margin']:.3f}), but must persist "
                    f"{self.params.persistence_cycles} cycles "
                    f"(streak {streak}); staying."
                ),
                values,
            )

        self._pending = None

        return Decision(
            self.name,
            original.current_network,
            best["network_id"],
            True,
            (
                f"'{best['network_id']}' clears the soft scan-adjusted "
                f"margin: gain {best['gain']:+.3f} >= "
                f"{best['adjusted_margin']:.3f}; "
                f"scan evidence {best['scan_evidence']:.2f}; "
                f"persistence satisfied ({streak} cycles)."
            ),
            values,
        )