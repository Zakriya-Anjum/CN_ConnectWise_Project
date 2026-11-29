"""Unit tests for Batch 1: Algorithms A, B, C, the data model and the generator.

Run from the project root:   python -m pytest -v
"""
import pytest

from algorithms.common import ClientView, Decision, LiveMeasurement, Network, ScanEntry
from algorithms.fixed_priority import FixedPriorityAlgorithm
from algorithms.qos_baseline import (QosBaselineAlgorithm, QosConfig, compute_qos_score,
                                     normalise_latency, normalise_loss, normalise_rssi,
                                     normalise_throughput)
from algorithms.rssi_hysteresis import RssiHysteresisAlgorithm
from simulation.network_generator import load_scenario
from simulation.scenario_runner import ground_truth_best, run_scenario

CFG = QosConfig()


def make_view(entries, current=None, live=None):
    """entries: list of (id, rssi, available). live: (tp, lat, loss) for the current network."""
    scan = [ScanEntry(i, i.title(), r, a) for i, r, a in entries]
    live_m = None
    if current is not None and live is not None:
        rssi = next(r for i, r, _ in entries if i == current)
        live_m = LiveMeasurement(current, rssi, live[0], live[1], live[2])
    return ClientView(current, scan, live_m)


# ---------------- data model ----------------
def test_network_validation_rejects_bad_values():
    with pytest.raises(ValueError):
        Network("x", "X", 10.0, 10, 10, 0)        # RSSI cannot be positive
    with pytest.raises(ValueError):
        Network("x", "X", -50, -1, 10, 0)         # negative throughput
    with pytest.raises(ValueError):
        Network("x", "X", -50, 10, 10, 150)       # loss > 100 %


def test_live_measurement_must_match_current_network():
    with pytest.raises(ValueError):
        ClientView("a", [ScanEntry("a", "A", -50)], LiveMeasurement("b", -50, 1, 1, 0))


def test_client_view_hides_ground_truth_of_other_networks():
    view = load_scenario(1).client_view()
    assert all(isinstance(e, ScanEntry) for e in view.scan)       # scan has RSSI only
    assert view.live.network_id == view.current_network_id        # live = current only


# ---------------- Algorithm A ----------------
def test_fixed_priority_selects_first_available():
    view = make_view([("campus", -70, True), ("library", -50, True)], current="library", live=(10, 20, 0))
    d = FixedPriorityAlgorithm(["campus", "library"]).decide(view)
    assert d.selected_network == "campus" and d.switch_recommended


def test_fixed_priority_skips_unavailable_preferred():
    view = make_view([("campus", -70, False), ("library", -50, True)])
    d = FixedPriorityAlgorithm(["campus", "library"]).decide(view)
    assert d.selected_network == "library"


def test_fixed_priority_no_available_networks():
    view = make_view([("campus", -70, False), ("library", -50, False)])
    d = FixedPriorityAlgorithm(["campus", "library"]).decide(view)
    assert d.selected_network is None and not d.switch_recommended


def test_fixed_priority_stays_when_already_best():
    view = make_view([("campus", -70, True)], current="campus", live=(10, 20, 0))
    assert not FixedPriorityAlgorithm(["campus"]).decide(view).switch_recommended


def test_fixed_priority_needs_nonempty_list():
    with pytest.raises(ValueError):
        FixedPriorityAlgorithm([])


# ---------------- Algorithm B ----------------
def test_rssi_improvement_with_negative_dbm():
    view = make_view([("cur", -60, True), ("alt", -52, True)], current="cur", live=(10, 20, 0))
    d = RssiHysteresisAlgorithm(5.0).decide(view)
    assert d.values["improvement_db"] == pytest.approx(8.0)


def test_rssi_hysteresis_prevents_small_switch():
    view = make_view([("cur", -60, True), ("alt", -58, True)], current="cur", live=(10, 20, 0))
    d = RssiHysteresisAlgorithm(5.0).decide(view)
    assert not d.switch_recommended and d.selected_network == "cur"
    assert d.values["improvement_db"] == pytest.approx(2.0)


def test_rssi_hysteresis_allows_large_improvement():
    view = make_view([("cur", -60, True), ("alt", -52, True)], current="cur", live=(10, 20, 0))
    d = RssiHysteresisAlgorithm(5.0).decide(view)
    assert d.switch_recommended and d.selected_network == "alt"


def test_rssi_exact_threshold_switches():
    view = make_view([("cur", -60, True), ("alt", -55, True)], current="cur", live=(10, 20, 0))
    assert RssiHysteresisAlgorithm(5.0).decide(view).switch_recommended


def test_rssi_ignores_unavailable_candidate():
    view = make_view([("cur", -60, True), ("alt", -40, False)], current="cur", live=(10, 20, 0))
    assert not RssiHysteresisAlgorithm(5.0).decide(view).switch_recommended


def test_rssi_missing_current_joins_strongest():
    view = make_view([("a", -70, True), ("b", -50, True)])
    d = RssiHysteresisAlgorithm(5.0).decide(view)
    assert d.selected_network == "b" and d.switch_recommended


def test_rssi_no_candidates():
    d = RssiHysteresisAlgorithm(5.0).decide(make_view([("a", -70, False)]))
    assert d.selected_network is None and not d.switch_recommended


# ---------------- Algorithm C ----------------
def test_qos_normalisation_bounds():
    assert normalise_throughput(0, CFG) == 0 and normalise_throughput(500, CFG) == 1
    assert normalise_latency(0, CFG) == 1 and normalise_latency(1000, CFG) == 0
    assert normalise_loss(0, CFG) == 1 and normalise_loss(50, CFG) == 0
    assert normalise_rssi(-90, CFG) == 0 and normalise_rssi(-30, CFG) == 1
    assert normalise_rssi(-60, CFG) == pytest.approx(0.5)


def test_qos_score_in_unit_range():
    assert compute_qos_score(1000, 0, 0, -20, CFG) == pytest.approx(1.0)
    assert compute_qos_score(0, 100, 1000, -120, CFG) == pytest.approx(0.0)


def test_qos_score_directionality():
    base = dict(throughput_mbps=40, loss_pct=2, latency_ms=50, rssi_dbm=-60)
    q0 = compute_qos_score(cfg=CFG, **base)
    assert compute_qos_score(cfg=CFG, **{**base, "throughput_mbps": 60}) > q0   # more TP better
    assert compute_qos_score(cfg=CFG, **{**base, "rssi_dbm": -50}) > q0          # stronger RSSI better
    assert compute_qos_score(cfg=CFG, **{**base, "latency_ms": 100}) < q0        # more latency worse
    assert compute_qos_score(cfg=CFG, **{**base, "loss_pct": 5}) < q0            # more loss worse


def test_qos_config_rejects_bad_weights():
    with pytest.raises(ValueError):
        QosConfig(w_throughput=0.5, w_loss=0.5, w_latency=0.5, w_rssi=0.5)


def test_qos_no_trigger_when_quality_good():
    view = make_view([("cur", -60, True), ("alt", -40, True)], current="cur", live=(80, 10, 0))
    d = QosBaselineAlgorithm().decide(view)
    assert not d.switch_recommended and d.values["q_current"] >= 0.5


def test_qos_triggered_and_switches_with_enough_margin():
    view = make_view([("cur", -60, True), ("alt", -50, True)], current="cur", live=(3, 150, 6))
    d = QosBaselineAlgorithm(hysteresis_db=5.0).decide(view)
    assert d.switch_recommended and d.selected_network == "alt"


def test_qos_triggered_but_margin_too_small():
    view = make_view([("cur", -60, True), ("alt", -58, True)], current="cur", live=(3, 150, 6))
    d = QosBaselineAlgorithm(hysteresis_db=5.0).decide(view)
    assert not d.switch_recommended and d.selected_network == "cur"


def test_qos_uses_rssi_only_for_candidates():
    """Candidate with great real QoS but weak RSSI must NOT be chosen: C cannot see its QoS."""
    view = make_view([("cur", -55, True), ("alt", -70, True)], current="cur", live=(3, 150, 6))
    assert not QosBaselineAlgorithm().decide(view).switch_recommended


def test_qos_no_candidates_and_not_connected():
    d = QosBaselineAlgorithm().decide(make_view([("a", -60, False)]))
    assert d.selected_network is None
    d2 = QosBaselineAlgorithm().decide(make_view([("a", -60, True), ("b", -50, True)]))
    assert d2.selected_network == "b" and d2.switch_recommended


# ---------------- shared structure / runner / generator ----------------
def test_all_decisions_have_consistent_structure():
    decisions = run_scenario(load_scenario(2))
    assert len(decisions) == 3
    keys = {"algorithm", "current_network", "selected_network", "switch_recommended", "reason", "values"}
    for d in decisions:
        assert isinstance(d, Decision) and set(d.to_dict()) == keys
        assert isinstance(d.reason, str) and d.reason


def test_runner_is_repeatable():
    a = [d.to_dict() for d in run_scenario(load_scenario(1))]
    b = [d.to_dict() for d in run_scenario(load_scenario(1))]
    assert a == b


def test_seed_determinism_and_difference():
    s1 = load_scenario(1, seed=5, jitter=0.1).networks
    s2 = load_scenario(1, seed=5, jitter=0.1).networks
    s3 = load_scenario(1, seed=6, jitter=0.1).networks
    assert s1 == s2 and s1 != s3


def test_predefined_scenarios_behave_as_designed():
    assert ground_truth_best(load_scenario(1)) == "library"
    assert ground_truth_best(load_scenario(2)) == "library"
    s1 = {d.algorithm[0]: d.selected_network for d in run_scenario(load_scenario(1))}
    assert s1 == {"A": "campus", "B": "campus", "C": "campus"}   # all fooled by the strong signal
    with pytest.raises(ValueError):
        load_scenario(9)
