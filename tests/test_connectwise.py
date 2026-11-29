"""Tests for Algorithm D (ConnectWise)."""
import math

import pytest

from algorithms.common import ClientView, LiveMeasurement, ScanEntry
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams, switching_margin
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import QosConfig, compute_qos_score
from simulation.network_generator import load_scenario

QOS = QosConfig()


def view(entries, current, live):
    """entries: (id, rssi, available); live = (tp, lat, loss) of current network."""
    scan = [ScanEntry(i, i.title(), r, a) for i, r, a in entries]
    rssi = next(r for i, r, _ in entries if i == current)
    return ClientView(current, scan, LiveMeasurement(current, rssi, live[0], live[1], live[2]))


def fill(history, network_id, q, n=5, base_age=300.0, spacing=60.0):
    for j in range(n):
        history.add(network_id, -(base_age + j * spacing), q)


# ---------------- parameters / equations ----------------
def test_default_parameters_match_proposal():
    p = ConnectWiseParams(t_int_s=6.0)
    assert (p.tau_minutes, p.n0, p.k, p.m0, p.t_hold_s) == (30.0, 1.0, 0.2, 0.05, 600.0)
    assert p.tau_s == 1800.0                      # minutes -> seconds


def test_switching_cost_penalty():
    assert ConnectWiseParams(t_int_s=6.0).p_sw == pytest.approx(0.01)       # 6 / 600
    assert ConnectWiseParams(t_int_s=0.0).p_sw == 0.0
    assert ConnectWiseParams(t_int_s=60.0, t_hold_s=300.0).p_sw == pytest.approx(0.2)


def test_margin_formula_and_extremes():
    p = ConnectWiseParams(t_int_s=6.0)
    assert switching_margin(1.0, p) == pytest.approx(0.05 + 0.0 + 0.01)       # full confidence
    assert switching_margin(0.0, p) == pytest.approx(0.05 + 0.2 + 0.01)       # no confidence
    assert switching_margin(0.5, p) == pytest.approx(0.05 + 0.1 + 0.01)
    with pytest.raises(ValueError):
        switching_margin(1.5, p)


def test_low_confidence_needs_larger_margin():
    p = ConnectWiseParams()
    assert switching_margin(0.2, p) > switching_margin(0.8, p)


def test_params_validation():
    for kw in ({"tau_minutes": 0}, {"n0": 0}, {"k": -1}, {"persistence_cycles": 0}, {"t_hold_s": 0}):
        with pytest.raises(ValueError):
            ConnectWiseParams(**kw)


# ---------------- decisions ----------------
def test_switches_to_fresh_good_candidate():
    h = MeasurementHistory(); fill(h, "lib", 0.76)
    d = ConnectWiseAlgorithm(h).decide(view([("cur", -60, True), ("lib", -60, True)], "cur", (10, 90, 3)), 0.0)
    assert d.switch_recommended and d.selected_network == "lib"
    assert d.values["candidates"][0]["gain"] >= d.values["candidates"][0]["margin"]


def test_decision_matches_hand_computation():
    """5 observations of Q=0.76 aged 300..540 s, prior = median = 0.76."""
    h = MeasurementHistory(); fill(h, "lib", 0.76)
    p = ConnectWiseParams(t_int_s=6.0)
    d = ConnectWiseAlgorithm(h, p).decide(view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3)), 0.0)
    n_c = sum(math.exp(-(300 + 60 * j) / 1800) for j in range(5))
    conf = n_c / (n_c + 1)
    margin = 0.05 + 0.2 * (1 - conf) + 6 / 600
    q_s = compute_qos_score(10, 3, 90, -60, QOS)
    row = d.values["candidates"][0]
    assert row["confidence"] == pytest.approx(conf) and row["margin"] == pytest.approx(margin)
    assert row["q_hat"] == pytest.approx(0.76) and row["gain"] == pytest.approx(0.76 - q_s)


def test_stale_history_blocks_switch_but_fresh_allows_it():
    live = (10, 90, 3)
    entries = [("cur", -60, True), ("lib", -50, True)]
    fresh, stale = MeasurementHistory(), MeasurementHistory()
    fill(fresh, "lib", 0.76, base_age=300)
    fill(stale, "lib", 0.76, base_age=86400)
    # also store history for the current network so the median prior (~0.53) is not just the stale library value
    fill(fresh, "cur", 0.30, base_age=300)
    fill(stale, "cur", 0.30, base_age=86400)
    assert ConnectWiseAlgorithm(fresh).decide(view(entries, "cur", live), 0.0).switch_recommended
    assert not ConnectWiseAlgorithm(stale).decide(view(entries, "cur", live), 0.0).switch_recommended


def test_low_confidence_candidate_requires_bigger_gain():
    """Same estimate (0.60), same live Q, different confidence -> different outcome."""
    live = (10, 90, 3)                                    # Q_current ~ 0.41
    entries = [("cur", -60, True), ("lib", -50, True)]
    many, one = MeasurementHistory(), MeasurementHistory()
    fill(many, "lib", 0.60, n=10, base_age=60)            # high confidence
    fill(one, "lib", 0.60, n=1, base_age=60)              # single observation, low confidence
    d_many = ConnectWiseAlgorithm(many).decide(view(entries, "cur", live), 0.0)
    d_one = ConnectWiseAlgorithm(one).decide(view(entries, "cur", live), 0.0)
    m_many, m_one = d_many.values["candidates"][0], d_one.values["candidates"][0]
    assert m_many["confidence"] > m_one["confidence"] and m_many["margin"] < m_one["margin"]


def test_switching_cost_can_block_a_marginal_switch():
    h = MeasurementHistory(); fill(h, "lib", 0.60, n=10, base_age=60)
    v = view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3))
    cheap = ConnectWiseAlgorithm(h, ConnectWiseParams(t_int_s=1.0)).decide(v, 0.0)
    costly = ConnectWiseAlgorithm(h, ConnectWiseParams(t_int_s=120.0)).decide(v, 0.0)   # P_sw = 0.2
    assert cheap.switch_recommended and not costly.switch_recommended


def test_no_history_uses_prior_half_and_stays():
    d = ConnectWiseAlgorithm(MeasurementHistory()).decide(
        view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3)), 0.0)
    row = d.values["candidates"][0]
    assert row["q_hat"] == pytest.approx(0.5) and row["confidence"] == 0.0
    assert row["margin"] == pytest.approx(0.05 + 0.2 + 4 / 600)
    assert not d.switch_recommended


def test_unavailable_candidate_ignored():
    h = MeasurementHistory(); fill(h, "lib", 0.9)
    d = ConnectWiseAlgorithm(h).decide(view([("cur", -60, True), ("lib", -50, False)], "cur", (10, 90, 3)), 0.0)
    assert not d.switch_recommended and d.selected_network == "cur"


def test_no_alternatives_and_no_networks():
    v = view([("cur", -60, True)], "cur", (10, 90, 3))
    assert not ConnectWiseAlgorithm().decide(v, 0.0).switch_recommended
    empty = ClientView(None, [ScanEntry("a", "A", -60, False)])
    assert ConnectWiseAlgorithm().decide(empty, 0.0).selected_network is None


def test_not_connected_joins_best_estimate():
    h = MeasurementHistory(); fill(h, "a", 0.4); fill(h, "b", 0.8)
    v = ClientView(None, [ScanEntry("a", "A", -40), ScanEntry("b", "B", -70)])
    d = ConnectWiseAlgorithm(h).decide(v, 0.0)
    assert d.switch_recommended and d.selected_network == "b"      # highest Qhat beats stronger RSSI


def test_missing_live_measurement_stays():
    v = ClientView("cur", [ScanEntry("cur", "Cur", -60), ScanEntry("lib", "Lib", -50)], None)
    d = ConnectWiseAlgorithm().decide(v, 0.0)
    assert not d.switch_recommended and d.selected_network == "cur"


def test_candidate_choice_uses_largest_surplus():
    h = MeasurementHistory(); fill(h, "a", 0.70); fill(h, "b", 0.85)
    d = ConnectWiseAlgorithm(h).decide(
        view([("cur", -60, True), ("a", -45, True), ("b", -70, True)], "cur", (10, 90, 3)), 0.0)
    assert d.selected_network == "b"


# ---------------- persistence extension ----------------
def test_persistence_requires_consecutive_cycles():
    h = MeasurementHistory(); fill(h, "lib", 0.76)
    alg = ConnectWiseAlgorithm(h, ConnectWiseParams(persistence_cycles=3))
    v = view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3))
    assert not alg.decide(v, 0.0).switch_recommended
    assert not alg.decide(v, 30.0).switch_recommended
    assert alg.decide(v, 60.0).switch_recommended


def test_persistence_streak_resets_when_condition_fails():
    h = MeasurementHistory(); fill(h, "lib", 0.76)
    alg = ConnectWiseAlgorithm(h, ConnectWiseParams(persistence_cycles=2))
    good = view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3))
    fine = view([("cur", -60, True), ("lib", -50, True)], "cur", (90, 10, 0))   # current now excellent
    assert not alg.decide(good, 0.0).switch_recommended          # streak 1
    assert not alg.decide(fine, 30.0).switch_recommended         # fails -> reset
    assert not alg.decide(good, 60.0).switch_recommended         # streak 1 again
    assert alg.decide(good, 90.0).switch_recommended             # streak 2 -> switch


def test_default_persistence_is_off():
    h = MeasurementHistory(); fill(h, "lib", 0.76)
    v = view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3))
    assert ConnectWiseAlgorithm(h).decide(v, 0.0).switch_recommended        # first cycle already switches


# ---------------- information boundary / integration ----------------
def test_d_reads_only_client_view_and_history():
    """D must give identical results when only the ClientView is available (no ground truth passed)."""
    sc = load_scenario(1)
    h = MeasurementHistory()
    for n in sc.networks:
        fill(h, n.network_id, compute_qos_score(n.throughput_mbps, n.packet_loss_pct, n.latency_ms, n.rssi_dbm))
    d = ConnectWiseAlgorithm(h).decide(sc.client_view(), 0.0)
    assert d.selected_network in {"library", "hotspot"}            # not fooled by campus' strong RSSI


def test_decision_has_standard_structure():
    d = ConnectWiseAlgorithm().decide(view([("cur", -60, True), ("lib", -50, True)], "cur", (10, 90, 3)))
    assert set(d.to_dict()) == {"algorithm", "current_network", "selected_network",
                                "switch_recommended", "reason", "values"}
