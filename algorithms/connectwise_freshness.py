
"""D+Evidence+Freshness: ConnectWise with historical evidence and freshness."""

from __future__ import annotations

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm


class ConnectWiseFreshnessAlgorithm(ConnectWiseAlgorithm):
    """Require at least one observation no older than the freshness limit."""

    def __init__(
        self,
        history=None,
        params=None,
        name: str = "D+Evidence+Freshness",
        max_age_s: float = 1800.0,
    ):
        if max_age_s <= 0:
            raise ValueError("max_age_s must be greater than zero")

        super().__init__(history=history, params=params, name=name)
        self.max_age_s = float(max_age_s)

    def _is_fresh(self, network_id: str, now_s: float) -> bool:
        estimate = self.history.estimate(
            network_id,
            now_s,
            self.params.tau_s,
            self.params.n0,
        )

        return (
            estimate.num_observations > 0
            and estimate.newest_age_s is not None
            and estimate.newest_age_s <= self.max_age_s
        )

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        original = super().decide(view, now_s)

        available = view.available_entries()

        if not available:
            return original

        values = dict(original.values)
        values["freshness_limit_s"] = self.max_age_s

        # Handle disconnected or unavailable current network.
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
                if (
                    estimates[entry.network_id].num_observations > 0
                    and estimates[entry.network_id].newest_age_s is not None
                    and estimates[entry.network_id].newest_age_s <= self.max_age_s
                )
            ]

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
                    "No available candidate has sufficiently fresh historical evidence.",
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
                "Joining the highest-quality candidate with fresh historical evidence.",
                values,
            )

        # Preserve the original behavior when current live QoS is unavailable.
        if view.live is None:
            return Decision(
                self.name,
                original.current_network,
                original.selected_network,
                original.switch_recommended,
                original.reason,
                values,
            )

        rows = original.values.get("candidates", [])

        eligible = []

        for row in rows:
            network_id = row["network_id"]

            estimate = self.history.estimate(
                network_id,
                now_s,
                self.params.tau_s,
                self.params.n0,
            )

            newest_age = estimate.newest_age_s

            fresh = (
                estimate.num_observations > 0
                and newest_age is not None
                and newest_age <= self.max_age_s
            )

            row["newest_observation_age_s"] = newest_age
            row["freshness_eligible"] = fresh

            if fresh and row["passes"]:
                eligible.append(row)

        values["candidates"] = rows

        if not eligible:
            self.reset()

            return Decision(
                self.name,
                original.current_network,
                original.current_network,
                False,
                "No candidate with fresh historical evidence clears the switching margin; staying.",
                values,
            )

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
                f"'{best['network_id']}' has fresh historical evidence "
                f"(confidence {best['confidence']:.2f}) and clears "
                f"the switching margin: gain {best['gain']:+.3f} "
                f">= margin {best['margin']:.3f}."
            ),
            values,
        )
