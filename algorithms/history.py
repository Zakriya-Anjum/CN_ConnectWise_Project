"""Measurement history and the age-decay model (the core maths of ConnectWise).

Stores timestamped QoS observations (the quality score Q in [0, 1]) per network
in SQLite and computes, for a candidate network c at time ``now``:

    a_i   = now - t_i                      age of observation i            [seconds]
    w_i   = exp(-a_i / tau)                age-decay weight                [0..1]
    n_c   = sum_i w_i                      effective observation count     [dimensionless]
    C_c   = n_c / (n_c + n0)               confidence                      [0..1]
    Qhat  = (sum_i w_i*Q_i + n0*Q_prior) / (n_c + n0)   age-decayed estimate  [0..1]

All times inside this module are in SECONDS. tau is also stored in seconds
(ConnectWiseParams converts the proposal's 30 minutes to 1800 s).

Interpretation choices (flag in report):
  * Q_prior = median of ALL stored Q values (every network, timestamp <= now);
    0.5 if the store is empty. We read "all stored Q values" in the proposal as
    network-wide, so that a stale candidate is pulled towards a neutral value
    rather than towards its own (possibly outdated) observations.
  * Observations timestamped AFTER ``now`` are ignored (not yet measured).
"""
from __future__ import annotations

import math
import sqlite3
import statistics
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

DEFAULT_PRIOR = 0.5


@dataclass(frozen=True)
class Observation:
    """One stored QoS observation of a network."""

    network_id: str
    timestamp_s: float   # seconds on the experiment clock (may be negative = before start)
    quality: float       # normalised QoS score Q in [0, 1]
    source: str = "live"


@dataclass(frozen=True)
class HistoryEstimate:
    """Result of the age-decay model for one network."""

    network_id: str
    num_observations: int
    n_c: float                      # effective (age-weighted) observation count
    confidence: float               # C_c in [0, 1)
    q_hat: float                    # age-decayed quality estimate
    q_prior: float                  # prior used for shrinkage
    newest_age_s: Optional[float]   # age of the most recent observation, None if none


def decay_weight(age_s: float, tau_s: float) -> float:
    """w = exp(-age / tau). Age and tau must be in the same unit (seconds)."""
    if tau_s <= 0:
        raise ValueError("tau_s must be > 0")
    if age_s < 0:
        raise ValueError("age_s must be >= 0")
    return math.exp(-age_s / tau_s)


def median_prior(qualities: Sequence[float], default: float = DEFAULT_PRIOR) -> float:
    """Median of stored Q values, or ``default`` (0.5) when there are none."""
    return float(statistics.median(qualities)) if qualities else default


def estimate_from_observations(network_id: str, observations: Iterable[Observation], now_s: float,
                               tau_s: float, n0: float, q_prior: float) -> HistoryEstimate:
    """Apply the proposal's equations to a list of observations (pure function)."""
    if n0 <= 0:
        raise ValueError("n0 must be > 0")
    if tau_s <= 0:
        raise ValueError("tau_s must be > 0")
    if not 0.0 <= q_prior <= 1.0:
        raise ValueError("q_prior must be in [0, 1]")
    used = [o for o in observations if o.timestamp_s <= now_s]
    weights = [decay_weight(now_s - o.timestamp_s, tau_s) for o in used]
    n_c = sum(weights)
    weighted_q = sum(w * o.quality for w, o in zip(weights, used))
    q_hat = (weighted_q + n0 * q_prior) / (n_c + n0)
    confidence = n_c / (n_c + n0)
    newest = min((now_s - o.timestamp_s for o in used), default=None)
    return HistoryEstimate(network_id, len(used), n_c, confidence, q_hat, q_prior, newest)


class MeasurementHistory:
    """SQLite-backed store of observations.

    ``db_path=":memory:"`` (default) is a throw-away store; pass a file path to
    persist observations between runs (re-open the same path to reload them).
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, isolation_level=None)  # autocommit
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS observations ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, network_id TEXT NOT NULL, "
            "timestamp_s REAL NOT NULL, quality REAL NOT NULL "
            "CHECK (quality >= 0 AND quality <= 1), source TEXT NOT NULL DEFAULT 'live')")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_net_time ON observations(network_id, timestamp_s)")

    # ---- writing ----
    def add(self, network_id: str, timestamp_s: float, quality: float, source: str = "live") -> None:
        """Store one observation. Quality must be a finite number in [0, 1]."""
        if not network_id:
            raise ValueError("network_id must be non-empty")
        if not math.isfinite(timestamp_s):
            raise ValueError("timestamp_s must be finite")
        if not (math.isfinite(quality) and 0.0 <= quality <= 1.0):
            raise ValueError(f"quality must be in [0, 1], got {quality}")
        self._conn.execute("INSERT INTO observations (network_id, timestamp_s, quality, source) VALUES (?,?,?,?)",
                           (network_id, float(timestamp_s), float(quality), source))

    def clear(self) -> None:
        self._conn.execute("DELETE FROM observations")

    def forget_before(self, network_id: str, timestamp_s: float) -> int:
        """Delete one network's observations older than ``timestamp_s``; returns how many were deleted.
        Not used by the original Algorithm D; only by the D-R extension (contradiction reset)."""
        cur = self._conn.execute("DELETE FROM observations WHERE network_id = ? AND timestamp_s < ?",
                                 (network_id, float(timestamp_s)))
        return cur.rowcount

    # ---- reading ----
    def observations(self, network_id: Optional[str] = None) -> List[Observation]:
        """All observations (optionally for one network), oldest first."""
        sql = "SELECT network_id, timestamp_s, quality, source FROM observations"
        args: tuple = ()
        if network_id is not None:
            sql += " WHERE network_id = ?"
            args = (network_id,)
        sql += " ORDER BY timestamp_s, id"
        return [Observation(*row) for row in self._conn.execute(sql, args)]

    def count(self, network_id: Optional[str] = None) -> int:
        return len(self.observations(network_id))

    def prior(self, now_s: Optional[float] = None, default: float = DEFAULT_PRIOR) -> float:
        """Q_prior: median of all stored Q values up to ``now_s`` (all if None); default if none."""
        sql, args = "SELECT quality FROM observations", ()
        if now_s is not None:
            sql, args = sql + " WHERE timestamp_s <= ?", (now_s,)
        return median_prior([r[0] for r in self._conn.execute(sql, args)], default)

    def estimate(self, network_id: str, now_s: float, tau_s: float, n0: float,
                 q_prior: Optional[float] = None, default_prior: float = DEFAULT_PRIOR) -> HistoryEstimate:
        """Age-decayed estimate and confidence for one network (safe with no history)."""
        if q_prior is None:
            q_prior = self.prior(now_s, default_prior)
        return estimate_from_observations(network_id, self.observations(network_id), now_s, tau_s, n0, q_prior)

    # ---- lifecycle ----
    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "MeasurementHistory":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
