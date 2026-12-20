
"""D+Evidence: ConnectWise with a minimum historical-evidence requirement.

This extension preserves the original Algorithm D equations and switching
margin. It only excludes disconnected candidates with zero observations.
"""

from __future__ import annotations

from typing import Optional

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm


class ConnectWiseEvidenceAlgorithm(ConnectWiseAlgorithm):
    """Algorithm D with a minimum requirement of one historical observation."""

    def __init__(
        self,
        history=None,
        params=None,
        name: str = "D+Evidence",
    ):
        super().__init__(history=history, params=params, name=name)

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        # First obtain the original Algorithm D decision.
        original = super().decide(view, now_s)

        # No available networks: preserve the original result.
        available = view.available_entries()
        if not available:
            return original

        # If disconnected, only join a network with historical evidence.
        if not view.current_is_usable():
            q_prior = self.history.prior(
                now_s, self.params.prior_default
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

            eligible = [
                entry for entry in available
                if estimates[entry.network_id].num_observations > 0
            ]

            values = dict(original.values)
            values["evidence_requirement"] = 1
            values["eligible_candidates"] = [
                entry.network_id for entry in eligible
            ]

            if not eligible:
                self.reset()
                return Decision(
                    self.name,
                    view.current_network_id,
                    None,
                    False,
                    "No available candidate has historical QoS evidence.",
                    values,
                )

            best = sorted(
                eligible,
                key=lambda entry: (
                    -estimates[entry.network_id].q_hat,
                    -entry.rssi_dbm,
                    entry.network_id,
                ),
            )[0]

            values["q_hat_selected"] = estimates[best.network_id].q_hat

            return Decision(
                self.name,
                view.current_network_id,
                best.network_id,
                True,
                "Joining the highest-quality candidate with historical evidence.",
                values,
            )

        # If the current network has no live measurement, preserve D's decision.
        if view.live is None:
            return original

        # For a connected network, filter D's passing candidates.
        rows = original.values.get("candidates", [])

        eligible = [
            row for row in rows
            if row["num_observations"] > 0 and row["passes"]
        ]

        values = dict(original.values)
        values["evidence_requirement"] = 1

        for row in rows:
            row["evidence_eligible"] = row["num_observations"] > 0

        values["candidates"] = rows

        # No historically supported candidate passes the switching rule.
        if not eligible:
            self.reset()

            return Decision(
                self.name,
                original.current_network,
                original.current_network,
                False,
                "No candidate with historical evidence clears the switching margin; staying.",
                values,
            )

        # Choose the eligible candidate with the largest switching surplus.
        best = sorted(
            eligible,
            key=lambda row: (
                -row["surplus"],
                -row["rssi_dbm"],
                row["network_id"],
            ),
        )[0]

        self.reset()

        return Decision(
            self.name,
            original.current_network,
            best["network_id"],
            True,
            (
                f"'{best['network_id']}' has historical evidence "
                f"(confidence {best['confidence']:.2f}) and clears "
                f"the switching margin: gain {best['gain']:+.3f} "
                f">= margin {best['margin']:.3f}."
            ),
            values,
        )
