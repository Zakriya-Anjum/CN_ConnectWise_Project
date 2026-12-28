
"""D-R: ConnectWise + contradiction reset with a stable global prior.

Extension only. Original Algorithm D is unchanged.

When old observations contradict a fresh live measurement:
- Remove those observations from the affected network's active history.
- Retain them in a separate archive used ONLY for the global prior.
- This prevents a local reset from unexpectedly changing estimates
  for unrelated candidate networks.
"""
from __future__ import annotations

from statistics import median
from typing import Optional

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams
from algorithms.history import MeasurementHistory, decay_weight
from algorithms.qos_baseline import compute_qos_score


class _PriorArchiveView:
    """History interface for D's decision with archived observations in its prior."""

    def __init__(self, history: MeasurementHistory, archive: list) -> None:
        self._history = history
        self._archive = archive

    def prior(self, now_s=None, default=0.5) -> float:
        active = self._history.observations()
        qualities = [
            o.quality for o in active
            if now_s is None or o.timestamp_s <= now_s
        ]
        qualities.extend(
            o.quality for o in self._archive
            if now_s is None or o.timestamp_s <= now_s
        )
        return float(median(qualities)) if qualities else default

    def estimate(self, network_id, now_s, tau_s, n0, q_prior=None,
                 default_prior=0.5):
        return self._history.estimate(
            network_id, now_s, tau_s, n0, q_prior, default_prior
        )


class ConnectWiseResetAlgorithm(ConnectWiseAlgorithm):
    def __init__(
        self,
        history: Optional[MeasurementHistory] = None,
        params: Optional[ConnectWiseParams] = None,
        reset_threshold: float = 0.15,
        min_effective_obs: float = 1.0,
        name: str = "DR: ConnectWise + contradiction reset (extension)",
    ) -> None:
        super().__init__(history, params, name)

        if reset_threshold <= 0:
            raise ValueError("reset_threshold must be > 0")
        if min_effective_obs < 0:
            raise ValueError("min_effective_obs must be >= 0")

        self.reset_threshold = reset_threshold
        self.min_effective_obs = min_effective_obs
        self.reset_events = 0
        self._prior_archive = []

    def reset(self) -> None:
        """Start an independent run."""
        super().reset()
        self.reset_events = 0
        self._prior_archive = []

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        if view.live is None or not view.current_is_usable():
            return super().decide(view, now_s)

        lv = view.live
        p = self.params
        current_id = view.current_network_id

        q_live = compute_qos_score(
            lv.throughput_mbps,
            lv.packet_loss_pct,
            lv.latency_ms,
            lv.rssi_dbm,
            p.qos,
        )

        older = [
            o for o in self.history.observations(current_id)
            if o.timestamp_s < now_s
        ]

        weights = [
            decay_weight(now_s - o.timestamp_s, p.tau_s)
            for o in older
        ]
        n_eff = sum(weights)

        reset_happened = False

        if older and n_eff >= self.min_effective_obs and n_eff > 0:
            q_hist = sum(
                w * o.quality for w, o in zip(weights, older)
            ) / n_eff

            if abs(q_live - q_hist) > self.reset_threshold:
                # Archive observations before deleting them. They no longer
                # influence this network's estimate, but remain in Q_prior.
                self._prior_archive.extend(older)

                self.history.forget_before(current_id, now_s)
                self.reset_events += 1
                reset_happened = True

        if not reset_happened:
            return super().decide(view, now_s)

        # Use the archived-prior view only for the inherited D decision.
        # The real history object remains available for future writes/resets.
        actual_history = self.history
        try:
            self.history = _PriorArchiveView(
                actual_history,
                self._prior_archive,
            )
            return super().decide(view, now_s)
        finally:
            self.history = actual_history
