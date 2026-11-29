"""Tests for the observation-logging policy and the data-flow boundary (live / stored / ground truth)."""
import pytest

from algorithms.common import Network
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import compute_qos_score
from simulation.logging_policy import LoggingConfig, ObservationLogger
from simulation.timeline import (ChangeEvent, TimelineConfig, generate_noise, run_timeline, seed_history,
                                 true_quality)


# ---------------- policy unit tests ----------------
def test_default_policy_is_per_visit_and_config_validates():
    assert LoggingConfig().policy == "per_visit"
    for bad in ({"policy": "bogus"}, {"interval_s": 0}, {"tail_s": -1}):
        with pytest.raises(ValueError):
            LoggingConfig(**bad)


def test_every_probe_stores_each_probe():
    lg = ObservationLogger(LoggingConfig("every_probe"))
    assert lg.on_probe("a", 0, 0.5) == [("a", 0, 0.5)]
    assert lg.on_probe("a", 30, 0.6) == [("a", 30, 0.6)]
    assert lg.on_departure("a", 30) == []


def test_per_visit_stores_nothing_until_departure_then_mean_of_tail():
    lg = ObservationLogger(LoggingConfig("per_visit", tail_s=60.0))
    for t, q in [(0, 0.9), (30, 0.8), (60, 0.4), (90, 0.2)]:
        assert lg.on_probe("a", t, q) == []
    out = lg.on_departure("a", 90)
    assert len(out) == 1 and out[0][:2] == ("a", 90)
    assert out[0][2] == pytest.approx((0.4 + 0.2) / 2)          # window (30, 90] -> probes at 60 and 90


def test_per_visit_short_visit_uses_available_probes_and_visits_are_separate():
    lg = ObservationLogger(LoggingConfig("per_visit", tail_s=60.0))
    lg.on_probe("a", 0, 0.7)
    assert lg.on_departure("a", 0)[0][2] == pytest.approx(0.7)
    lg.on_probe("b", 30, 0.3)
    assert lg.on_departure("b", 30)[0][2] == pytest.approx(0.3)   # nothing leaks from the previous visit
    assert lg.on_departure("b", 60) == []                         # departure with no buffered probes


def test_interval_policy_stores_mean_per_interval_and_discards_partial():
    lg = ObservationLogger(LoggingConfig("interval", interval_s=60.0))
    assert lg.on_probe("a", 0, 0.2) == [] and lg.on_probe("a", 30, 0.4) == []
    out = lg.on_probe("a", 60, 0.6)
    assert out == [("a", 60, pytest.approx(0.4))]                 # mean of 0.2, 0.4, 0.6
    lg.on_probe("a", 90, 0.9)
    assert lg.on_departure("a", 90) == []                         # partial interval is discarded


# ---------------- integration: simulator ----------------
def two_nets():
    return (Network("cur", "Cur", -60.0, 10.0, 90.0, 3.0), Network("alt", "Alt", -50.0, 60.0, 20.0, 0.5))


def cfg(policy, **kw):
    base = dict(networks=two_nets(), initial_network_id="cur", duration_s=600.0, step_s=30.0,
                live_noise_rel=0.0, rssi_noise_db=0.0, logging=LoggingConfig(policy))
    base.update(kw)
    return TimelineConfig(**base)


def stored_count(policy):
    c = cfg(policy)
    h = MeasurementHistory()
    run_timeline(c, ConnectWiseAlgorithm(h, ConnectWiseParams(t_int_s=4.0)), generate_noise(c, 1), h)
    return h, c


def test_per_visit_removes_current_network_flooding():
    every, _ = stored_count("every_probe")
    visit, _ = stored_count("per_visit")
    assert every.count("cur") == 20                       # one per 30 s probe
    assert visit.count() <= 1                             # at most the single departure summary


def test_prior_is_not_dominated_by_current_network_under_per_visit():
    """Seeds: current 0.4 (x5), candidate 0.8 (x5). Under every_probe the live log drags the median to the
    current network's Q; under per_visit the median stays at the seed median."""
    def prior_after(policy):
        c = cfg(policy, history_seeds=tuple(
            __import__("simulation.timeline", fromlist=["HistorySeed"]).HistorySeed(n, 600.0 + 60 * j, q)
            for n, q in (("cur", 0.40), ("alt", 0.80)) for j in range(5)))
        h = MeasurementHistory(); seed_history(h, c.history_seeds)
        from algorithms.fixed_priority import FixedPriorityAlgorithm
        run_timeline(c, FixedPriorityAlgorithm(["cur"]), generate_noise(c, 1), h)   # stays on cur and logs
        return h.prior(now_s=c.duration_s)
    q_live_cur = true_quality(two_nets()[0], cfg("per_visit").qos)           # noise-free live Q of 'cur' (~0.42)
    assert prior_after("every_probe") == pytest.approx(q_live_cur, abs=1e-9)  # flooded: prior = current network's Q
    assert prior_after("per_visit") == pytest.approx(0.60, abs=1e-9)          # seed median is preserved


# ---------------- no ground-truth leakage ----------------
def test_stored_values_come_from_live_probes_not_ground_truth():
    """Noise-free probes: stored Q equals the Q of the PROBED network; with measurement noise the stored Q
    differs from the true Q (so it cannot be the ground truth)."""
    c = cfg("every_probe")
    h = MeasurementHistory()
    from algorithms.fixed_priority import FixedPriorityAlgorithm
    run_timeline(c, FixedPriorityAlgorithm(["cur"]), generate_noise(c, 1), h)
    q_true = true_quality(two_nets()[0], c.qos)
    assert all(o.quality == pytest.approx(q_true) for o in h.observations("cur"))
    noisy = cfg("every_probe", live_noise_rel=0.2, rssi_noise_db=3.0)
    h2 = MeasurementHistory()
    run_timeline(noisy, FixedPriorityAlgorithm(["cur"]), generate_noise(noisy, 1), h2)
    assert any(abs(o.quality - q_true) > 1e-6 for o in h2.observations("cur"))


def test_never_visited_network_gets_no_history():
    c = cfg("every_probe")
    h = MeasurementHistory()
    from algorithms.fixed_priority import FixedPriorityAlgorithm
    run_timeline(c, FixedPriorityAlgorithm(["cur"]), generate_noise(c, 1), h)      # never leaves 'cur'
    assert h.count("alt") == 0                                                    # truth of 'alt' never stored


def test_algorithm_view_has_no_ground_truth_fields():
    from simulation.timeline import build_view
    c = cfg("per_visit")
    v = build_view({n.network_id: n for n in c.networks}, generate_noise(c, 1)[0], "cur")
    assert not hasattr(v.scan[0], "throughput_mbps") and v.live.network_id == "cur"


def test_original_d_defaults_unchanged():
    p = ConnectWiseParams()
    assert (p.tau_minutes, p.n0, p.k, p.m0, p.t_hold_s, p.persistence_cycles, p.prior_default) == \
           (30.0, 1.0, 0.2, 0.05, 600.0, 1, 0.5)
