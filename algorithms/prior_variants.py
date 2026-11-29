"""Alternative Q_prior definitions.  *** SENSITIVITY ANALYSIS ONLY - NOT the proposed method ***

The primary Algorithm D uses the global median prior of ``MeasurementHistory`` (as submitted). These
subclasses change ONLY how Q_prior is obtained; the age-decay, confidence, estimate and margin equations
in ConnectWiseAlgorithm are untouched. They exist to show how much the prior definition matters.

  FixedPriorHistory            Q_prior = 0.5 always (the proposal's empty-history constant, used always)
  PerCandidatePriorHistory     Q_prior = median of the candidate's OWN stored Q (0.5 if none). Note: with
                               little confidence the estimate then stays at the stale value instead of
                               moving to a neutral one, i.e. it removes the shrinkage under test.
  PerNetworkMeanPriorHistory   Q_prior = median over networks of each network's mean stored Q (one vote per
                               network, so sampling rate cannot dominate)
"""
from __future__ import annotations

import statistics
from typing import Optional

from algorithms.history import DEFAULT_PRIOR, HistoryEstimate, MeasurementHistory, estimate_from_observations


class FixedPriorHistory(MeasurementHistory):
    def prior(self, now_s: Optional[float] = None, default: float = DEFAULT_PRIOR) -> float:
        return DEFAULT_PRIOR


class PerCandidatePriorHistory(MeasurementHistory):
    def estimate(self, network_id: str, now_s: float, tau_s: float, n0: float,
                 q_prior: Optional[float] = None, default_prior: float = DEFAULT_PRIOR) -> HistoryEstimate:
        obs = self.observations(network_id)
        own = [o.quality for o in obs if o.timestamp_s <= now_s]
        prior = float(statistics.median(own)) if own else default_prior
        return estimate_from_observations(network_id, obs, now_s, tau_s, n0, prior)


class PerNetworkMeanPriorHistory(MeasurementHistory):
    def prior(self, now_s: Optional[float] = None, default: float = DEFAULT_PRIOR) -> float:
        means = []
        for nid in sorted({o.network_id for o in self.observations()}):
            q = [o.quality for o in self.observations(nid) if now_s is None or o.timestamp_s <= now_s]
            if q:
                means.append(sum(q) / len(q))
        return float(statistics.median(means)) if means else default
