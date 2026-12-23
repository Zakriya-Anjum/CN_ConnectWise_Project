
"""D-Scan: ConnectWise with scan-evidence-adjusted confidence."""

from __future__ import annotations

from typing import Dict, List

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm, switching_margin


class ConnectWiseScanAlgorithm(ConnectWiseAlgorithm):
    """Algorithm D with scan evidence incorporated into candidate confidence."""

    def __init__(
        self,
        history=None,
        params=None,
        name: str = "D-Scan",
        min_scan_evidence: float = 0.25,
    ):
        if not 0.0 <= min_scan_evidence <= 1.0:
            raise ValueError("min_scan_evidence must be between 0 and 1")

        super().__init__(
            history=history,
            params=params,
            name=name,
        )

        self.min_scan_evidence = min_scan_evidence

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        # Save the persistence state before calling Algorithm D.
        # The parent method updates this state using the original D rule.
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
        values["min_scan_evidence"] = self.min_scan_evidence

        # No usable current connection: require scan evidence before joining.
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

            eligible = [
                entry
                for entry in available
                if evidence[entry.network_id] >= self.min_scan_evidence
            ]

            values["scan_evidence"] = evidence
            values["eligible_candidates"] = [
                entry.network_id for entry in eligible
            ]

            if not eligible:
                return Decision(
                    self.name,
                    view.current_network_id,
                    None,
                    False,
                    "No available candidate has sufficient scan evidence.",
                    values,
                )

            best = sorted(
                eligible,
                key=lambda entry: (
                    -estimates[entry.network_id].q_hat,
                    -evidence[entry.network_id],
                    -entry.rssi_dbm,
                    entry.network_id,
                ),
            )[0]

            values["q_hat_selected"] = estimates[best.network_id].q_hat
            values["selected_scan_evidence"] = evidence[best.network_id]

            return Decision(
                self.name,
                view.current_network_id,
                best.network_id,
                True,
                "Joining the highest-quality candidate with sufficient scan evidence.",
                values,
            )

        # Without a live measurement, preserve original Algorithm D behaviour.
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

        # Restore the state from before the parent decision.
        # D-Scan must maintain its own persistence streak based on its
        # adjusted switching rule, not the original D rule.
        self._pending = pending_before

        rows: List[Dict] = original.values.get("candidates", [])
        eligible = []

        for row in rows:
            network_id = row["network_id"]
            scan_score = view.scan_evidence.get(network_id, 0.0)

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

            row["scan_evidence_eligible"] = (
                scan_score >= self.min_scan_evidence
            )

            row["passes_d_scan"] = (
                row["scan_evidence_eligible"]
                and row["gain"] >= adjusted_margin
            )

            if row["passes_d_scan"]:
                eligible.append(row)

        values["candidates"] = rows

        if not eligible:
            self._pending = None

            return Decision(
                self.name,
                original.current_network,
                original.current_network,
                False,
                "No candidate with sufficient scan evidence clears the adjusted switching margin; staying.",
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

        # Apply persistence to the D-Scan candidate, not the original D result.
        streak = (
            self._pending[1] + 1
            if self._pending and self._pending[0] == best["network_id"]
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
                    f"'{best['network_id']}' clears the D-Scan margin "
                    f"(gain {best['gain']:+.3f} >= "
                    f"{best['adjusted_margin']:.3f}) but must persist "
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
                f"'{best['network_id']}' clears the D-Scan margin: "
                f"gain {best['gain']:+.3f} >= "
                f"adjusted margin {best['adjusted_margin']:.3f}; "
                f"scan evidence {best['scan_evidence']:.2f}; "
                f"persistence satisfied ({streak} cycles)."
            ),
            values,
        )
