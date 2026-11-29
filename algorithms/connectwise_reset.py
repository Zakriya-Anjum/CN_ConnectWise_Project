"""D-R: ConnectWise + contradiction reset.  *** EXTENSION - NOT part of the Stage 1 proposal ***

Motivation (technical audit): in Algorithm D a sudden quality drop of a well-sampled network is outvoted by
its long good history, because the Stage 1 equations weight observations by AGE only. D can then bounce
between two bad networks. D-R adds ONE rule in front of the unchanged D decision:

    If a fresh live measurement of the connected network disagrees with that network's own stored
    (age-weighted) history by more than ``reset_threshold`` (Q units), forget that network's older
    observations (only that network; other networks' history is untouched).

Details
  * Disagreement = | Q_live - sum(w_i Q_i)/sum(w_i) | > reset_threshold, using the SAME decay weights as D.
  * The check needs at least ``min_effective_obs`` of effective evidence (sum w_i); otherwise D's
    confidence is already ~0 and there is nothing meaningful to contradict.
  * After a reset the network simply has no history (prior, low confidence); the unchanged D rules apply.
  * Defaults (0.15, 1.0) are a-priori choices (about 3x the low-noise probe std of Q); they are swept in
    Experiment 10, not tuned.
  * Known risk: a transient dip also triggers a reset, which throws away good history (tested in Exp. 10).
The decision equations, margin and parameters are inherited unchanged from ConnectWiseAlgorithm.
"""
from __future__ import annotations

from typing import Optional

from algorithms.common import ClientView, Decision
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams
from algorithms.history import MeasurementHistory, decay_weight
from algorithms.qos_baseline import compute_qos_score


class ConnectWiseResetAlgorithm(ConnectWiseAlgorithm):
    def __init__(self, history: Optional[MeasurementHistory] = None, params: Optional[ConnectWiseParams] = None,
                 reset_threshold: float = 0.15, min_effective_obs: float = 1.0,
                 name: str = "DR: ConnectWise + contradiction reset (extension)") -> None:
        super().__init__(history, params, name)
        if reset_threshold <= 0:
            raise ValueError("reset_threshold must be > 0")
        if min_effective_obs < 0:
            raise ValueError("min_effective_obs must be >= 0")
        self.reset_threshold = reset_threshold
        self.min_effective_obs = min_effective_obs
        self.reset_events = 0

    def reset(self) -> None:
        """Start of an independent run: clear persistence streak and the reset counter."""
        super().reset()
        self.reset_events = 0

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        if view.live is not None and view.current_is_usable():
            lv, p = view.live, self.params
            q_live = compute_qos_score(lv.throughput_mbps, lv.packet_loss_pct, lv.latency_ms, lv.rssi_dbm, p.qos)
            older = [o for o in self.history.observations(view.current_network_id) if o.timestamp_s < now_s]
            weights = [decay_weight(now_s - o.timestamp_s, p.tau_s) for o in older]
            n_eff = sum(weights)
            if older and n_eff >= self.min_effective_obs and n_eff > 0:
                q_hist = sum(w * o.quality for w, o in zip(weights, older)) / n_eff
                if abs(q_live - q_hist) > self.reset_threshold:
                    self.history.forget_before(view.current_network_id, now_s)
                    self.reset_events += 1
        return super().decide(view, now_s)
