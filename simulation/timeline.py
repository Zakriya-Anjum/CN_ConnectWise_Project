
"""Time-based simulator: runs one algorithm through a scripted timeline.

Every step, the client receives a noisy Wi-Fi scan and, when connected,
a noisy live probe of the current network.

Scan evidence is calculated exclusively from scan-visible information:
network presence, RSSI variation, and observation freshness.

GROUND TRUTH is used only by the evaluator, never by the algorithms.
All randomness is seeded for fair and repeatable comparisons.
"""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple

from algorithms.common import ClientView, LiveMeasurement, Network, ScanEntry
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import QosConfig, compute_qos_score
from real_world.scan_reliability import (
    ScanObservation,
    summarize_network_scans,
)
from algorithms.scan_evidence import calculate_scan_evidence
from simulation.logging_policy import LoggingConfig, ObservationLogger


NO_PROBE_PREFIXES = ("A:", "B:")


@dataclass(frozen=True)
class ChangeEvent:
    """At time_s the named network's true values change."""

    time_s: float
    network_id: str
    changes: Dict[str, float]


@dataclass(frozen=True)
class HistorySeed:
    """A stored observation made age_s seconds before the run starts."""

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
    step_s: float = 30.0
    interruption_s: float = 4.0
    live_noise_rel: float = 0.05
    rssi_noise_db: float = 1.5
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    poor_threshold: float = 0.5
    tolerance_q: float = 0.05
    min_gain: float = 0.05
    reversal_window_s: float = 300.0
    event_times_s: Tuple[float, ...] = (0.0,)
    qos: QosConfig = field(default_factory=QosConfig)

    # D-Scan simulation settings.
    scan_history_size: int = 5
    scan_max_age_s: float = 15.0
    scan_mad_scale_db: float = 6.0
    scan_min_observations: int = 3

    def __post_init__(self) -> None:
        if self.initial_network_id not in {
            n.network_id for n in self.networks
        }:
            raise ValueError(
                "initial_network_id must be one of the networks"
            )

        if (
            self.duration_s <= 0
            or self.step_s <= 0
            or self.interruption_s < 0
        ):
            raise ValueError(
                "duration_s and step_s must be > 0, "
                "interruption_s >= 0"
            )

        if self.scan_history_size < 1:
            raise ValueError("scan_history_size must be >= 1")

        if (
            not math.isfinite(self.scan_max_age_s)
            or self.scan_max_age_s <= 0
        ):
            raise ValueError(
                "scan_max_age_s must be finite and > 0"
            )

        if (
            not math.isfinite(self.scan_mad_scale_db)
            or self.scan_mad_scale_db <= 0
        ):
            raise ValueError(
                "scan_mad_scale_db must be finite and > 0"
            )

        if self.scan_min_observations < 1:
            raise ValueError("scan_min_observations must be >= 1")

    @property
    def n_steps(self) -> int:
        return int(round(self.duration_s / self.step_s))


@dataclass
class StepRecord:
    t_s: float
    on_network: str
    decision_made: bool
    switched: bool
    true_q_on: float
    best_network: Optional[str]
    best_q: float
    outage_s: float
    poor_s: float


@dataclass
class SwitchRecord:
    t_s: float
    from_network: str
    to_network: str
    true_gain: float
    forced: bool


@dataclass
class RunResult:
    steps: List[StepRecord]
    switches: List[SwitchRecord]
    probes: int


def true_network_at(
    config: TimelineConfig,
    network_id: str,
    t_s: float,
) -> Network:
    """Ground-truth state at time t."""

    net = next(
        n for n in config.networks
        if n.network_id == network_id
    )

    for ev in sorted(config.events, key=lambda e: e.time_s):
        if ev.network_id == network_id and ev.time_s <= t_s:
            net = replace(net, **ev.changes)

    return net


def true_quality(net: Network, qos: QosConfig) -> float:
    return compute_qos_score(
        net.throughput_mbps,
        net.packet_loss_pct,
        net.latency_ms,
        net.rssi_dbm,
        qos,
    )


def generate_noise(
    config: TimelineConfig,
    seed: int,
) -> List[Dict[str, Tuple[float, float, float, float]]]:
    """Generate identical measurement noise for fair algorithm comparisons."""

    rng = random.Random(seed)
    noise = []

    for _ in range(config.n_steps):
        row = {}

        for net in config.networks:
            row[net.network_id] = (
                rng.gauss(0.0, config.rssi_noise_db),
                rng.gauss(0.0, config.live_noise_rel),
                rng.gauss(0.0, config.live_noise_rel),
                rng.gauss(0.0, config.live_noise_rel),
            )

        noise.append(row)

    return noise


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def build_view(
    states: Dict[str, Network],
    noise_row,
    current: str,
    qos_unused=None,
    scan_evidence: Optional[Dict[str, float]] = None,
) -> ClientView:
    """Build the client-visible view; never expose other networks' QoS."""

    scan = [
        ScanEntry(
            nid,
            net.name,
            _clip(
                net.rssi_dbm + noise_row[nid][0],
                -119.0,
                -1.0,
            ),
            net.available,
        )
        for nid, net in states.items()
    ]

    live = None
    cur = states[current]

    if cur.available:
        r, f_tp, f_lat, f_loss = noise_row[current]

        live = LiveMeasurement(
            current,
            _clip(cur.rssi_dbm + r, -119.0, -1.0),
            max(0.0, cur.throughput_mbps * (1.0 + f_tp)),
            max(0.0, cur.latency_ms * (1.0 + f_lat)),
            _clip(
                cur.packet_loss_pct * (1.0 + f_loss),
                0.0,
                100.0,
            ),
        )

    return ClientView(
        current,
        scan,
        live,
        scan_evidence or {},
    )


def seed_history(history: MeasurementHistory, seeds) -> None:
    for seed in seeds:
        history.add(
            seed.network_id,
            -seed.age_s,
            seed.quality,
            source="seed",
        )


def calculate_window_scan_evidence(
    scan_window,
    network_ids,
    now_s: float,
    config: TimelineConfig,
) -> Dict[str, float]:
    """Calculate scan evidence from the rolling scan window.

    Each item in scan_window is (timestamp, observations_from_that_scan).
    Networks absent from a scan contribute to the expected scan count,
    but do not contribute an observation.
    """

    observations = [
        observation
        for _, scan_observations in scan_window
        for observation in scan_observations
    ]

    expected_scans = len(scan_window)
    evidence_scores: Dict[str, float] = {}

    for network_id in network_ids:
        reliability = summarize_network_scans(
            observations=observations,
            network_id=network_id,
            expected_scans=expected_scans,
            now_s=now_s,
            max_age_s=config.scan_max_age_s,
        )

        if reliability is None:
            evidence_scores[network_id] = 0.0
            continue

        evidence = calculate_scan_evidence(
            reliability,
            max_age_s=config.scan_max_age_s,
            mad_scale_db=config.scan_mad_scale_db,
            min_observations=config.scan_min_observations,
        )

        evidence_scores[network_id] = evidence.score

    return evidence_scores


def run_timeline(
    config: TimelineConfig,
    algorithm,
    noise,
    history: Optional[MeasurementHistory] = None,
) -> RunResult:
    """Run one algorithm through the timeline."""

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

    # Rolling window of the latest scan cycles.
    # Each scan contains only visible, available networks.
    scan_window = deque(maxlen=config.scan_history_size)

    for k in range(config.n_steps):
        t = k * config.step_s

        states = {
            n.network_id: true_network_at(
                config,
                n.network_id,
                t,
            )
            for n in config.networks
        }

        q_true = {
            nid: (
                true_quality(net, config.qos)
                if net.available
                else 0.0
            )
            for nid, net in states.items()
        }

        available = [
            nid for nid, net in states.items()
            if net.available
        ]

        best = (
            sorted(
                available,
                key=lambda nid: (-q_true[nid], nid),
            )[0]
            if available
            else None
        )

        # Generate a client-visible scan every simulation step,
        # including steps spent in a switching interruption.
        view = build_view(states, noise[k], current)

        scan_observations = [
            ScanObservation(
                timestamp_s=t,
                network_id=entry.network_id,
                rssi_dbm=entry.rssi_dbm,
            )
            for entry in view.scan
            if entry.available
        ]

        scan_window.append((t, scan_observations))

        scan_evidence = calculate_window_scan_evidence(
            scan_window=scan_window,
            network_ids=states.keys(),
            now_s=t,
            config=config,
        )

        # All algorithms receive the same scan evidence.
        # Original Algorithm D simply ignores this additional field.
        view = replace(
            view,
            scan_evidence=scan_evidence,
        )

        decision_made = False
        switched = False

        if outage_left <= 0:
            decision_made = True

            if view.live is not None:
                if uses_probes:
                    probes += 1

                if history is not None:
                    # Store only the noisy live measurement of the
                    # currently connected network.
                    lv = view.live

                    q_probe = compute_qos_score(
                        lv.throughput_mbps,
                        lv.packet_loss_pct,
                        lv.latency_ms,
                        lv.rssi_dbm,
                        config.qos,
                    )

                    for nid, ts, quality in logger.on_probe(
                        current,
                        t,
                        q_probe,
                    ):
                        history.add(
                            nid,
                            ts,
                            quality,
                            source="live",
                        )

            decision = (
                algorithm.decide(view, t)
                if is_d
                else algorithm.decide(view)
            )

            target = decision.selected_network

            if (
                decision.switch_recommended
                and target is not None
                and target != current
            ):
                switches.append(
                    SwitchRecord(
                        t,
                        current,
                        target,
                        q_true[target] - q_true[current],
                        forced=not states[current].available,
                    )
                )

                if history is not None:
                    for nid, ts, quality in logger.on_departure(
                        current,
                        t,
                    ):
                        history.add(
                            nid,
                            ts,
                            quality,
                            source="live",
                        )

                current = target
                switched = True
                outage_left = config.interruption_s

        outage_in_step = min(
            outage_left,
            config.step_s,
        )

        outage_left -= outage_in_step

        q_on = q_true[current]

        poor = outage_in_step + (
            config.step_s - outage_in_step
        ) * (
            1.0 if q_on < config.poor_threshold else 0.0
        )

        steps.append(
            StepRecord(
                t,
                current,
                decision_made,
                switched,
                q_on,
                best,
                q_true[best] if best else 0.0,
                outage_in_step,
                poor,
            )
        )

    return RunResult(
        steps=steps,
        switches=switches,
        probes=probes,
    )
