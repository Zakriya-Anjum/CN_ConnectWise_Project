"""Observation-logging policy: decides what the simulated client STORES in its history.

Three different kinds of data exist in the simulator and must not be mixed:
  1. LIVE measurements  - noisy probes of the connected network (ClientView.live). Used by the algorithm
                          to judge the CURRENT network (confidence 1). Never stored directly.
  2. HISTORICAL memory  - observations in MeasurementHistory. Written ONLY by this logger (derived from
                          live probes) plus pre-run "seed" observations that model earlier sessions.
  3. GROUND TRUTH       - the true network values and true Q. Used only by the evaluator (timeline
                          metrics). It never enters the logger, the history or the algorithms.

Why a policy is needed: storing every probe (30 s) makes the connected network dominate the history
(e.g. 60 of 75 stored observations), so the global median prior drifts to the CURRENT network's quality,
and correlated probes inflate the effective count n_c. The Stage 1 equations treat observations as
evidence, so a stored observation should be roughly independent evidence.

Policies
  per_visit    (DEFAULT) one observation per network visit, written when the client LEAVES: the mean Q of
               the probes in the last ``tail_s`` seconds of the visit (half-open window (t-tail_s, t]).
               Chosen because one visit ~ one independent piece of evidence and the value reflects the
               condition at departure.
  interval     one observation per ``interval_s`` seconds of connection: the mean Q of that interval's
               probes, stored at the end of the interval. A partial interval is discarded on departure.
  every_probe  the original Batch 2 behaviour (one observation per probe). Kept for comparison only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

POLICIES = ("per_visit", "interval", "every_probe")
StoredObservation = Tuple[str, float, float]   # (network_id, timestamp_s, quality)


@dataclass(frozen=True)
class LoggingConfig:
    policy: str = "per_visit"
    interval_s: float = 300.0   # used by the "interval" policy
    tail_s: float = 60.0        # used by the "per_visit" policy

    def __post_init__(self) -> None:
        if self.policy not in POLICIES:
            raise ValueError(f"policy must be one of {POLICIES}, got {self.policy!r}")
        if self.interval_s <= 0 or self.tail_s <= 0:
            raise ValueError("interval_s and tail_s must be > 0")


class ObservationLogger:
    """Turns live-probe quality values into the observations that are written to the history."""

    def __init__(self, config: Optional[LoggingConfig] = None) -> None:
        self.config = config if config is not None else LoggingConfig()
        self._network: Optional[str] = None
        self._buffer: List[Tuple[float, float]] = []      # (time, Q) of probes in the current visit/interval

    def on_probe(self, network_id: str, t_s: float, quality: float) -> List[StoredObservation]:
        """Call for every live probe. Returns observations to store now (possibly none)."""
        if network_id != self._network:                    # a new visit starts
            self._network, self._buffer = network_id, []
        pol = self.config.policy
        if pol == "every_probe":
            return [(network_id, t_s, quality)]
        self._buffer.append((t_s, quality))
        if pol == "interval" and t_s - self._buffer[0][0] >= self.config.interval_s:
            mean_q = sum(q for _, q in self._buffer) / len(self._buffer)
            self._buffer = []
            return [(network_id, t_s, mean_q)]
        return []

    def on_departure(self, network_id: str, t_s: float) -> List[StoredObservation]:
        """Call when the client leaves ``network_id`` at time t_s (after that step's probe)."""
        out: List[StoredObservation] = []
        if self.config.policy == "per_visit" and network_id == self._network and self._buffer:
            tail = [q for t, q in self._buffer if t > t_s - self.config.tail_s]
            if tail:
                out.append((network_id, t_s, sum(tail) / len(tail)))
        self._network, self._buffer = None, []
        return out
