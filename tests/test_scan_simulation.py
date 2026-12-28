
import math

from algorithms.common import Decision, Network
from real_world.scan_reliability import ScanObservation
from simulation.timeline import (
    TimelineConfig,
    calculate_window_scan_evidence,
    generate_noise,
    run_timeline,
)


def make_config(**kwargs):
    values = dict(
        networks=(
            Network("cur", "Current", -60, 20, 40, 1),
            Network("alt", "Alternative", -65, 30, 30, 1),
        ),
        initial_network_id="cur",
        duration_s=180,
        step_s=30,
        rssi_noise_db=0,
        live_noise_rel=0,
    )
    values.update(kwargs)
    return TimelineConfig(**values)


def test_perfect_scan_history_produces_full_evidence():
    config = make_config()

    window = [
        (
            float(t),
            [
                ScanObservation(
                    timestamp_s=float(t),
                    network_id="alt",
                    rssi_dbm=-60,
                )
            ],
        )
        for t in (0, 30, 60, 90, 120)
    ]

    scores = calculate_window_scan_evidence(
        window,
        ["alt"],
        now_s=120,
        config=config,
    )

    assert scores["alt"] == 1.0


def test_intermittent_detection_reduces_evidence():
    config = make_config()

    window = []

    for t in (0, 30, 60, 90, 120):
        observations = []

        if t in (0, 30, 120):
            observations.append(
                ScanObservation(
                    timestamp_s=float(t),
                    network_id="alt",
                    rssi_dbm=-60,
                )
            )

        window.append((float(t), observations))

    scores = calculate_window_scan_evidence(
        window,
        ["alt"],
        now_s=120,
        config=config,
    )

    assert scores["alt"] == 0.6


def test_rssi_variation_reduces_evidence():
    config = make_config()

    rssis = [-50, -55, -60, -65, -70]

    window = []

    for t, rssi in zip((0, 30, 60, 90, 120), rssis):
        window.append(
            (
                float(t),
                [
                    ScanObservation(
                        timestamp_s=float(t),
                        network_id="alt",
                        rssi_dbm=float(rssi),
                    )
                ],
            )
        )

    scores = calculate_window_scan_evidence(
        window,
        ["alt"],
        now_s=120,
        config=config,
    )

    assert 0.0 < scores["alt"] < 1.0


def test_no_detection_produces_zero_evidence():
    config = make_config()

    window = [
        (float(t), [])
        for t in (0, 30, 60, 90, 120)
    ]

    scores = calculate_window_scan_evidence(
        window,
        ["alt"],
        now_s=120,
        config=config,
    )

    assert scores["alt"] == 0.0


def test_scan_evidence_is_deterministic():
    config = make_config()
    noise = generate_noise(config, seed=42)

    class RecordingAlgorithm:
        name = "TestRecorder"

        def __init__(self):
            self.evidence_seen = []

        def decide(self, view):
            self.evidence_seen.append(dict(view.scan_evidence))

            return Decision(
                algorithm=self.name,
                current_network=view.current_network_id,
                selected_network=view.current_network_id,
                switch_recommended=False,
                reason="Test recorder",
            )

    first = RecordingAlgorithm()
    second = RecordingAlgorithm()

    run_timeline(config, first, noise)
    run_timeline(config, second, noise)

    assert first.evidence_seen == second.evidence_seen
    assert len(first.evidence_seen) == config.n_steps


def test_algorithm_receives_scan_evidence_for_all_networks():
    config = make_config()

    class RecordingAlgorithm:
        name = "TestRecorder"

        def __init__(self):
            self.evidence_seen = []

        def decide(self, view):
            self.evidence_seen.append(dict(view.scan_evidence))

            return Decision(
                algorithm=self.name,
                current_network=view.current_network_id,
                selected_network=view.current_network_id,
                switch_recommended=False,
                reason="Test recorder",
            )

    algorithm = RecordingAlgorithm()

    run_timeline(
        config,
        algorithm,
        generate_noise(config, seed=1),
    )

    assert len(algorithm.evidence_seen) == config.n_steps

    for evidence in algorithm.evidence_seen:
        assert set(evidence) == {"cur", "alt"}
        assert all(0.0 <= score <= 1.0 for score in evidence.values())
