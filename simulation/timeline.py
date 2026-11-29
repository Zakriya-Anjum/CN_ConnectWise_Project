"""Time-based simulator: runs one algorithm through a scripted timeline.

Every `step_s` seconds the algorithm sees a ClientView (noisy scan RSSI of all
networks + noisy LIVE probe of the connected network only) and may switch.
A switch causes an outage of `interruption_s` seconds (no decisions are made
while offline). GROUND TRUTH (true network values, true Q) is used only to
score the run, never given to the algorithm.

All randomness comes from a seed. Noise is pre-generated per (step, network), so
every algorithm in the same run sees identical measurement noise (fair comparison).
This is a SIMULATION, not real Wi-Fi measurement.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple

from algorithms.common import ClientView, LiveMeasurement, Network, ScanEntry
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import QosConfig, compute_qos_score
from simulation.logging_policy import LoggingConfig, ObservationLogger

NO_PROBE_PREFIXES = ("A:", "B:")   # A and B never probe the live link (RSSI/availability only)


@dataclass(frozen=True)
class ChangeEvent:
    """At ``time_s`` the named network's true values change (keys = Network field names)."""

    time_s: float
    network_id: str
    changes: Dict[str, float]


@dataclass(frozen=True)
class HistorySeed:
    """A stored observation made ``age_s`` seconds BEFORE the run starts (t = 0)."""

    network_id: str
    age_s: float
    quality: float


@dataclass(frozen=True)
class TimelineConfig:
    networks: Tuple[Network, ...]
    initial_network_id: str
    events: Tuple[ChangeEvent, ...] = ()
    history_seeds: Tuple[HistorySeed, ...] = ()
    duration_s: float = 1800.0
    step_s: float = 30.0                 # decision period
    interruption_s: float = 4.0          # true outage per switch (and T_int given to D)
    live_noise_rel: float = 0.05         # relative std of live throughput/latency/loss probes
    rssi_noise_db: float = 1.5           # std of RSSI readings [dB]
    logging: LoggingConfig = field(default_factory=LoggingConfig)   # what the client STORES (default: one per visit)
    poor_threshold: float = 0.5          # true Q below this = poor connection
    tolerance_q: float = 0.05            # tolerance for "near-best" decision accuracy
    min_gain: float = 0.05               # a switch with true gain below this is unnecessary
    reversal_window_s: float = 300.0     # a switch undone within this time is unnecessary
    event_times_s: Tuple[float, ...] = (0.0,)  # moments after which recovery time is measured
    qos: QosConfig = field(default_factory=QosConfig)

    def __post_init__(self) -> None:
        if self.initial_network_id not in {n.network_id for n in self.networks}:
            raise ValueError("initial_network_id must be one of the networks")
        if self.duration_s <= 0 or self.step_s <= 0 or self.interruption_s < 0:
            raise ValueError("duration_s and step_s must be > 0, interruption_s >= 0")

    @property
    def n_steps(self) -> int:
        return int(round(self.duration_s / self.step_s))


@dataclass
class StepRecord:
    t_s: float
    on_network: str            # network we are connected to AFTER this step's decision
    decision_made: bool
    switched: bool
    true_q_on: float           # ground-truth Q of on_network (0 if unavailable)
    best_network: Optional[str]  # ground-truth best available network
    best_q: float
    outage_s: float            # seconds of this step spent offline
    poor_s: float              # seconds of this step counted as poor connection


@dataclass
class SwitchRecord:
    t_s: float
    from_network: str
    to_network: str
    true_gain: float           # true Q(to) - true Q(from) at switch time (evaluator only)
    forced: bool               # True if the old network was unavailable


@dataclass
class RunResult:
    steps: List[StepRecord]
    switches: List[SwitchRecord]
    probes: int


def true_network_at(config: TimelineConfig, network_id: str, t_s: float) -> Network:
    """Ground-truth state of a network at time t (base values + events up to t)."""
    net = next(n for n in config.networks if n.network_id == network_id)
    for ev in sorted(config.events, key=lambda e: e.time_s):
        if ev.network_id == network_id and ev.time_s <= t_s:
            net = replace(net, **ev.changes)
    return net


def true_quality(net: Network, qos: QosConfig) -> float:
    return compute_qos_score(net.throughput_mbps, net.packet_loss_pct, net.latency_ms, net.rssi_dbm, qos)


def generate_noise(config: TimelineConfig, seed: int) -> List[Dict[str, Tuple[float, float, float, float]]]:
    """noise[step][network_id] = (rssi_dB, tp_factor, latency_factor, loss_factor)."""
    rng = random.Random(seed)
    noise = []
    for _ in range(config.n_steps):
        row = {}
        for net in config.networks:
            row[net.network_id] = (rng.gauss(0.0, config.rssi_noise_db),
                                   rng.gauss(0.0, config.live_noise_rel),
                                   rng.gauss(0.0, config.live_noise_rel),
                                   rng.gauss(0.0, config.live_noise_rel))
        noise.append(row)
    return noise


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def build_view(states: Dict[str, Network], noise_row, current: str, qos_unused=None) -> ClientView:
    """What the client can observe: noisy scan of all networks + noisy live probe of the current one."""
    scan = [ScanEntry(nid, net.name, _clip(net.rssi_dbm + noise_row[nid][0], -119.0, -1.0), net.available)
            for nid, net in states.items()]
    live = None
    cur = states[current]
    if cur.available:
        r, f_tp, f_lat, f_loss = noise_row[current]
        live = LiveMeasurement(current, _clip(cur.rssi_dbm + r, -119.0, -1.0),
                               max(0.0, cur.throughput_mbps * (1.0 + f_tp)),
                               max(0.0, cur.latency_ms * (1.0 + f_lat)),
                               _clip(cur.packet_loss_pct * (1.0 + f_loss), 0.0, 100.0))
    return ClientView(current, scan, live)


def seed_history(history: MeasurementHistory, seeds) -> None:
    for s in seeds:
        history.add(s.network_id, -s.age_s, s.quality, source="seed")


def run_timeline(config: TimelineConfig, algorithm, noise, history: Optional[MeasurementHistory] = None) -> RunResult:
    """Run one algorithm through the timeline and return the trace (for metrics)."""
    uses_probes = not algorithm.name.startswith(NO_PROBE_PREFIXES)
    is_d = isinstance(algorithm, ConnectWiseAlgorithm)
    if is_d:
        algorithm.reset()
    current = config.initial_network_id
    outage_left = 0.0
    logger = ObservationLogger(config.logging)
    steps: List[StepRecord] = []
    switches: List[SwitchRecord] = []
    probes = 0

    for k in range(config.n_steps):
        t = k * config.step_s
        states = {n.network_id: true_network_at(config, n.network_id, t) for n in config.networks}
        q_true = {nid: (true_quality(n, config.qos) if n.available else 0.0) for nid, n in states.items()}
        avail = [nid for nid, n in states.items() if n.available]
        best = sorted(avail, key=lambda i: (-q_true[i], i))[0] if avail else None

        decision_made = switched = False
        if outage_left <= 0:
            decision_made = True
            view = build_view(states, noise[k], current)
            if view.live is not None:
                if uses_probes:
                    probes += 1
                if history is not None:
                    # the logger sees ONLY the noisy live probe of the connected network (never ground truth)
                    lv = view.live
                    q_probe = compute_qos_score(lv.throughput_mbps, lv.packet_loss_pct, lv.latency_ms,
                                                lv.rssi_dbm, config.qos)
                    for nid, ts, q in logger.on_probe(current, t, q_probe):
                        history.add(nid, ts, q, source="live")
            decision = algorithm.decide(view, t) if is_d else algorithm.decide(view)
            target = decision.selected_network
            if decision.switch_recommended and target is not None and target != current:
                switches.append(SwitchRecord(t, current, target, q_true[target] - q_true[current],
                                             forced=not states[current].available))
                if history is not None:
                    for nid, ts, q in logger.on_departure(current, t):
                        history.add(nid, ts, q, source="live")
                current, switched, outage_left = target, True, config.interruption_s

        outage_in_step = min(outage_left, config.step_s)
        outage_left -= outage_in_step
        q_on = q_true[current]
        poor = outage_in_step + (config.step_s - outage_in_step) * (1.0 if q_on < config.poor_threshold else 0.0)
        steps.append(StepRecord(t, current, decision_made, switched, q_on, best,
                                q_true[best] if best else 0.0, outage_in_step, poor))
    return RunResult(steps, switches, probes)
