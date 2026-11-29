"""Algorithm C - QoS-aware baseline with a fixed hysteresis margin.

Based on the structure of Chu et al. (Sensors 2023), as described in our Stage 1
proposal:  Q = w_TP*TP_s + w_PL*PL_s + w_AT*AT_s + w_RSSI*RSSI_s
with latency in place of application priority (AT).

ASSUMPTIONS (ours, NOT values from the paper - flag in the report):
  1. Normalisation is linear with fixed caps (see QosConfig). The paper uses
     min-max normalisation; fixed caps are used here so scores are comparable
     across time and between networks.
  2. Initial weights TP 0.35, PL 0.25, latency 0.20, RSSI 0.20.
  3. Information boundary: Q is computed from LIVE probes of the CONNECTED
     network only. Disconnected candidates are compared by RSSI only.
  4. Handover trigger: a handover is considered only when Q_current falls below
     ``qos_threshold`` (default 0.5, our choice).
  5. Fixed hysteresis margin: when triggered, the strongest-RSSI available
     candidate is chosen and we switch only if its RSSI exceeds the current
     RSSI by ``hysteresis_db`` (default 5 dB, our choice). The margin is a
     constant and does not depend on data age or confidence.
  No age-decayed confidence is used here; that belongs to Algorithm D.
"""
from __future__ import annotations

from dataclasses import dataclass

from algorithms.common import ClientView, Decision, strongest


@dataclass(frozen=True)
class QosConfig:
    """Weights and normalisation ranges for the QoS score (all configurable)."""

    w_throughput: float = 0.35
    w_loss: float = 0.25
    w_latency: float = 0.20
    w_rssi: float = 0.20
    max_throughput_mbps: float = 100.0   # >= this scores 1.0
    max_latency_ms: float = 200.0        # >= this scores 0.0
    max_loss_pct: float = 10.0           # >= this scores 0.0
    rssi_min_dbm: float = -90.0          # <= this scores 0.0
    rssi_max_dbm: float = -30.0          # >= this scores 1.0

    def __post_init__(self) -> None:
        weights = (self.w_throughput, self.w_loss, self.w_latency, self.w_rssi)
        if any(w < 0 for w in weights):
            raise ValueError("weights must be non-negative")
        if abs(sum(weights) - 1.0) > 1e-9:
            raise ValueError(f"weights must sum to 1, got {sum(weights)}")
        if min(self.max_throughput_mbps, self.max_latency_ms, self.max_loss_pct) <= 0:
            raise ValueError("normalisation caps must be positive")
        if self.rssi_max_dbm <= self.rssi_min_dbm:
            raise ValueError("rssi_max_dbm must be greater than rssi_min_dbm")


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, x))


def normalise_throughput(mbps: float, cfg: QosConfig) -> float:
    """Higher throughput -> higher score."""
    return _clip01(mbps / cfg.max_throughput_mbps)


def normalise_loss(loss_pct: float, cfg: QosConfig) -> float:
    """Higher loss -> LOWER score (inverted)."""
    return 1.0 - _clip01(loss_pct / cfg.max_loss_pct)


def normalise_latency(ms: float, cfg: QosConfig) -> float:
    """Higher latency -> LOWER score (inverted)."""
    return 1.0 - _clip01(ms / cfg.max_latency_ms)


def normalise_rssi(dbm: float, cfg: QosConfig) -> float:
    """Stronger (less negative) RSSI -> higher score."""
    return _clip01((dbm - cfg.rssi_min_dbm) / (cfg.rssi_max_dbm - cfg.rssi_min_dbm))


def compute_qos_score(throughput_mbps: float, loss_pct: float, latency_ms: float,
                      rssi_dbm: float, cfg: QosConfig = QosConfig()) -> float:
    """Weighted QoS score in [0, 1]; higher is always better."""
    return (cfg.w_throughput * normalise_throughput(throughput_mbps, cfg)
            + cfg.w_loss * normalise_loss(loss_pct, cfg)
            + cfg.w_latency * normalise_latency(latency_ms, cfg)
            + cfg.w_rssi * normalise_rssi(rssi_dbm, cfg))


class QosBaselineAlgorithm:
    name = "C: QoS Baseline (fixed margin)"

    def __init__(self, config: QosConfig = QosConfig(), qos_threshold: float = 0.5,
                 hysteresis_db: float = 5.0) -> None:
        if not 0.0 <= qos_threshold <= 1.0:
            raise ValueError("qos_threshold must be in [0, 1]")
        if hysteresis_db < 0:
            raise ValueError("hysteresis_db must be >= 0")
        self.config = config
        self.qos_threshold = qos_threshold
        self.hysteresis_db = hysteresis_db

    def decide(self, view: ClientView) -> Decision:
        current = view.current_network_id
        best_overall = strongest(view.available_entries())
        values = {"qos_threshold": self.qos_threshold, "hysteresis_db": self.hysteresis_db}

        if best_overall is None:
            return Decision(self.name, current, None, False, "No available networks.", values)

        # No usable connection -> no live QoS to evaluate; fall back to RSSI.
        if not view.current_is_usable() or view.live is None:
            return Decision(self.name, current, best_overall.network_id, True,
                            "No usable current network; joining the strongest available one.", values)

        live = view.live
        q_current = compute_qos_score(live.throughput_mbps, live.packet_loss_pct,
                                      live.latency_ms, live.rssi_dbm, self.config)
        values["q_current"] = q_current

        if q_current >= self.qos_threshold:
            return Decision(self.name, current, current, False,
                            f"Q_current={q_current:.3f} >= threshold {self.qos_threshold:.2f}; "
                            "no handover triggered.", values)

        # Triggered: candidates can only be compared by RSSI (no live QoS for them).
        others = [e for e in view.available_entries() if e.network_id != current]
        best = strongest(others)
        if best is None:
            return Decision(self.name, current, current, False,
                            f"Q_current={q_current:.3f} below threshold but no alternative is available.",
                            values)
        improvement = best.rssi_dbm - live.rssi_dbm
        values.update(best_candidate=best.network_id, best_rssi_dbm=best.rssi_dbm,
                      improvement_db=improvement)
        if improvement >= self.hysteresis_db:
            return Decision(self.name, current, best.network_id, True,
                            f"Q_current={q_current:.3f} below threshold; '{best.network_id}' is "
                            f"{improvement:.1f} dB stronger (>= {self.hysteresis_db:.1f} dB margin).",
                            values)
        return Decision(self.name, current, current, False,
                        f"Q_current={q_current:.3f} below threshold, but best candidate "
                        f"'{best.network_id}' is only {improvement:.1f} dB stronger "
                        f"(< {self.hysteresis_db:.1f} dB margin); staying.", values)
