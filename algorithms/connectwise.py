"""Algorithm D - ConnectWise: confidence-aware network selection (our proposal).

Decision rule (equations from the Stage 1 proposal, unchanged):
    w_i   = exp(-a_i / tau)            n_c = sum w_i            C_c = n_c / (n_c + n0)
    Qhat_c = (sum w_i*Q_i + n0*Q_prior) / (n_c + n0)
    P_sw  = T_int / T_hold
    M_c   = M0 + k*(1 - C_c) + P_sw
    switch from current s to candidate c  only if   Qhat_c - Q_s >= M_c

Information boundary: Q_s comes from LIVE probes of the connected network
(confidence 1, no decay). Every disconnected candidate is judged ONLY from stored
history; the scan gives availability. No ground truth is ever used.

Decisions we had to make (not specified in the proposal):
  * Several candidates pass -> choose the largest surplus (Qhat_c - Q_s - M_c);
    ties by stronger RSSI, then id.
  * Not connected / current network gone -> there is no Q_s and no reason to stay;
    join the candidate with the highest Qhat (ties by RSSI, then id).
  * Persistence (EXTENSION, off by default): ``persistence_cycles`` = number of
    consecutive decision cycles the SAME candidate must pass the rule before we
    switch. 1 = the pure proposal rule. It is stateful: call ``reset()`` between runs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from algorithms.common import ClientView, Decision
from algorithms.history import DEFAULT_PRIOR, MeasurementHistory
from algorithms.qos_baseline import QosConfig, compute_qos_score


@dataclass(frozen=True)
class ConnectWiseParams:
    """Parameters of Algorithm D (units in brackets)."""

    tau_minutes: float = 30.0     # [min] decay time constant; a 30-min-old observation has weight e^-1 = 0.37
    n0: float = 1.0               # [obs] prior strength: worth n0 fresh observations of the prior Q
    k: float = 0.2                # [Q units] extra margin when confidence is 0 (margin = M0 + k at C=0)
    m0: float = 0.05              # [Q units] base hysteresis margin (as in Chu et al.)
    t_hold_s: float = 600.0       # [s] expected time we stay on the new network
    t_int_s: float = 4.0          # [s] measured switch interruption (assumption: a few seconds)
    persistence_cycles: int = 1   # [cycles] 1 = off (pure proposal rule)
    prior_default: float = DEFAULT_PRIOR  # Q_prior when history is empty (0.5 per proposal)
    qos: QosConfig = field(default_factory=QosConfig)

    def __post_init__(self) -> None:
        if self.tau_minutes <= 0 or self.n0 <= 0 or self.t_hold_s <= 0:
            raise ValueError("tau_minutes, n0 and t_hold_s must be > 0")
        if self.k < 0 or self.m0 < 0 or self.t_int_s < 0:
            raise ValueError("k, m0 and t_int_s must be >= 0")
        if self.persistence_cycles < 1:
            raise ValueError("persistence_cycles must be >= 1")
        if not 0.0 <= self.prior_default <= 1.0:
            raise ValueError("prior_default must be in [0, 1]")

    @property
    def tau_s(self) -> float:
        """tau in seconds (ages are kept in seconds)."""
        return self.tau_minutes * 60.0

    @property
    def p_sw(self) -> float:
        """Switching-cost penalty P_sw = T_int / T_hold (both in seconds -> dimensionless Q units)."""
        return self.t_int_s / self.t_hold_s


def switching_margin(confidence: float, params: ConnectWiseParams) -> float:
    """M_c = M0 + k(1 - C_c) + P_sw."""
    if not 0.0 <= confidence <= 1.0:
        raise ValueError("confidence must be in [0, 1]")
    return params.m0 + params.k * (1.0 - confidence) + params.p_sw


class ConnectWiseAlgorithm:
    uses_history = True

    def __init__(self, history: Optional[MeasurementHistory] = None,
                 params: Optional[ConnectWiseParams] = None,
                 name: str = "D: ConnectWise") -> None:
        self.history = history if history is not None else MeasurementHistory()
        self.params = params if params is not None else ConnectWiseParams()
        self.name = name
        self._pending: Optional[Tuple[str, int]] = None  # (candidate id, consecutive passes)

    def reset(self) -> None:
        """Forget the persistence streak (call between independent runs)."""
        self._pending = None

    def decide(self, view: ClientView, now_s: float = 0.0) -> Decision:
        """Decide at time ``now_s`` (seconds on the same clock as the history timestamps)."""
        p = self.params
        current = view.current_network_id
        available = view.available_entries()
        values: Dict = {"tau_s": p.tau_s, "n0": p.n0, "k": p.k, "m0": p.m0, "p_sw": p.p_sw,
                        "persistence_cycles": p.persistence_cycles}

        if not available:
            self._pending = None
            return Decision(self.name, current, None, False, "No available networks.", values)

        q_prior = self.history.prior(now_s, p.prior_default)
        values["q_prior"] = q_prior
        estimates = {e.network_id: self.history.estimate(e.network_id, now_s, p.tau_s, p.n0, q_prior)
                     for e in available}

        # --- not connected / current network gone: join best estimate (no margin applies) ---
        if not view.current_is_usable():
            self._pending = None
            best = sorted(available, key=lambda e: (-estimates[e.network_id].q_hat, -e.rssi_dbm, e.network_id))[0]
            values["q_hat_selected"] = estimates[best.network_id].q_hat
            return Decision(self.name, current, best.network_id, True,
                            "No usable current network; joining the candidate with the highest "
                            "age-decayed estimate.", values)

        if view.live is None:
            self._pending = None
            return Decision(self.name, current, current, False,
                            "No live measurement of the current network, so Q_current is unknown; staying.",
                            values)

        # --- live Q of the connected network (confidence 1) ---
        live = view.live
        q_s = compute_qos_score(live.throughput_mbps, live.packet_loss_pct, live.latency_ms,
                                live.rssi_dbm, p.qos)
        values["q_current"] = q_s

        rows: List[Dict] = []
        for entry in available:
            if entry.network_id == current:
                continue
            est = estimates[entry.network_id]
            margin = switching_margin(est.confidence, p)
            gain = est.q_hat - q_s
            rows.append({"network_id": entry.network_id, "rssi_dbm": entry.rssi_dbm,
                         "num_observations": est.num_observations, "n_c": est.n_c,
                         "confidence": est.confidence, "q_hat": est.q_hat, "gain": gain,
                         "margin": margin, "surplus": gain - margin, "passes": gain >= margin})
        values["candidates"] = rows

        passing = [r for r in rows if r["passes"]]
        if not passing:
            self._pending = None
            if not rows:
                return Decision(self.name, current, current, False,
                                f"Q_current={q_s:.3f}; no alternative network is available.", values)
            near = max(rows, key=lambda r: r["surplus"])
            return Decision(self.name, current, current, False,
                            f"Q_current={q_s:.3f}; no candidate clears its margin (closest: "
                            f"'{near['network_id']}' gain {near['gain']:+.3f} < margin {near['margin']:.3f}); staying.",
                            values)

        best = sorted(passing, key=lambda r: (-r["surplus"], -r["rssi_dbm"], r["network_id"]))[0]
        streak = self._pending[1] + 1 if self._pending and self._pending[0] == best["network_id"] else 1
        values["persistence_streak"] = streak
        if streak < p.persistence_cycles:
            self._pending = (best["network_id"], streak)
            return Decision(self.name, current, current, False,
                            f"'{best['network_id']}' clears its margin (gain {best['gain']:+.3f} >= "
                            f"{best['margin']:.3f}) but must persist {p.persistence_cycles} cycles "
                            f"(streak {streak}); staying.", values)
        self._pending = None
        return Decision(self.name, current, best["network_id"], True,
                        f"Q_current={q_s:.3f}; '{best['network_id']}' estimate {best['q_hat']:.3f} "
                        f"(confidence {best['confidence']:.2f}) gains {best['gain']:+.3f} >= margin "
                        f"{best['margin']:.3f}.", values)
