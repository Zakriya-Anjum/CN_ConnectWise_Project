"""Tests for D-R, alternative priors, new scenarios, N/A metrics and exact vs tolerance accuracy."""
import math
import random

import pandas as pd
import pytest

from algorithms.common import ClientView, LiveMeasurement, Network, ScanEntry
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams
from algorithms.connectwise_reset import ConnectWiseResetAlgorithm
from algorithms.history import MeasurementHistory
from algorithms.prior_variants import FixedPriorHistory, PerCandidatePriorHistory, PerNetworkMeanPriorHistory
from experiments.cases import build_case
from experiments.common import algorithm_specs, run_one
from simulation.experiment_scenarios import dip_networks, drift_networks, quality_of, stale_networks
from simulation.metrics import compute_metrics
from simulation.timeline import (RunResult, StepRecord, TimelineConfig, generate_noise, true_network_at,
                                 true_quality)


def view(live_q_tuple, rssi=-60):
    tp, lat, loss = live_q_tuple
    return ClientView("cur", [ScanEntry("cur", "Cur", rssi), ScanEntry("lib", "Lib", -50)],
                      LiveMeasurement("cur", rssi, tp, lat, loss))


def fill(h, nid, q, n=5, base_age=60.0):
    for j in range(n):
        h.add(nid, -(base_age + 60.0 * j), q)


# ---------------- history.forget_before ----------------
def test_forget_before_only_affects_one_network_and_older_times():
    h = MeasurementHistory()
    h.add("a", -100, 0.5); h.add("a", 0, 0.6); h.add("b", -100, 0.7)
    assert h.forget_before("a", 0) == 1
    assert [o.timestamp_s for o in h.observations("a")] == [0] and h.count("b") == 1


# ---------------- D-R ----------------
GOOD, BAD = (80, 10, 0), (5, 150, 6)          # Q ~ 0.80 vs ~0.27 at -60 dBm


def test_dr_resets_only_affected_network_on_contradiction():
    h = MeasurementHistory(); fill(h, "cur", 0.80); fill(h, "lib", 0.60)
    alg = ConnectWiseResetAlgorithm(h, reset_threshold=0.15)
    alg.decide(view(BAD), 0.0)
    assert h.count("cur") == 0 and h.count("lib") == 5 and alg.reset_events == 1


def test_dr_does_not_reset_when_live_agrees_with_history():
    h = MeasurementHistory(); fill(h, "cur", 0.80)
    alg = ConnectWiseResetAlgorithm(h, reset_threshold=0.15)
    alg.decide(view(GOOD), 0.0)
    assert alg.reset_events == 0 and h.count("cur") == 5


def test_dr_threshold_is_configurable():
    for delta, expected in ((0.05, 1), (0.60, 0)):
        h = MeasurementHistory(); fill(h, "cur", 0.80)
        alg = ConnectWiseResetAlgorithm(h, reset_threshold=delta)
        alg.decide(view((50, 60, 1)), 0.0)                 # live Q ~0.62: disagreement ~0.18
        assert alg.reset_events == expected


def test_dr_ignores_negligible_stale_evidence():
    h = MeasurementHistory(); fill(h, "cur", 0.80, base_age=86400.0)    # weights ~ 0
    alg = ConnectWiseResetAlgorithm(h, reset_threshold=0.05)
    alg.decide(view(BAD), 0.0)
    assert alg.reset_events == 0


def test_dr_with_huge_threshold_is_identical_to_original_d():
    for q_live in (GOOD, BAD, (30, 80, 2)):
        h1, h2 = MeasurementHistory(), MeasurementHistory()
        for h in (h1, h2):
            fill(h, "cur", 0.7); fill(h, "lib", 0.65, base_age=300)
        d1 = ConnectWiseAlgorithm(h1).decide(view(q_live), 0.0)
        d2 = ConnectWiseResetAlgorithm(h2, reset_threshold=10.0).decide(view(q_live), 0.0)
        assert (d1.selected_network, d1.switch_recommended, d1.reason) == (d2.selected_network, d2.switch_recommended, d2.reason)


def test_dr_validation_and_reset_counter():
    with pytest.raises(ValueError):
        ConnectWiseResetAlgorithm(reset_threshold=0)
    alg = ConnectWiseResetAlgorithm()
    alg.reset_events = 3
    alg.reset()
    assert alg.reset_events == 0


def test_dr_on_step_change_and_noise_negative_control():
    """Step change: D-R resets at least once. Close-contest noise with no true change: no resets at default threshold."""
    specs = {s.key: s for s in algorithm_specs(keys=["DR"])}
    cfg = build_case("dynamic", 2026)
    _, _, _, alg = run_one(specs["DR"], cfg, generate_noise(cfg, 2026))
    assert alg.reset_events >= 1
    cfg = build_case("noise:medium", 2026)
    _, _, _, alg = run_one(specs["DR"], cfg, generate_noise(cfg, 2026))
    assert alg.reset_events == 0


# ---------------- alternative priors (sensitivity only) ----------------
def test_alternative_priors_differ_but_primary_is_unchanged():
    def build(cls):
        h = cls(); fill(h, "a", 0.2); fill(h, "b", 0.4, n=5); fill(h, "c", 0.9, n=1)
        return h
    base, fixed, percand, netmean = (build(c) for c in (MeasurementHistory, FixedPriorHistory,
                                                        PerCandidatePriorHistory, PerNetworkMeanPriorHistory))
    assert base.prior(0.0) == pytest.approx(0.4)                    # median of all 11 stored values
    assert fixed.prior(0.0) == 0.5
    assert netmean.prior(0.0) == pytest.approx(0.4)                 # median of (0.2, 0.4, 0.9)
    est = percand.estimate("c", 0.0, 1800.0, 1.0)
    assert est.q_prior == pytest.approx(0.9)                        # candidate's own median


# ---------------- scenarios ----------------
def test_stale_geometries_differ_in_current_quality():
    mild, _ = stale_networks("dropped", "mild")
    severe, _ = stale_networks("dropped", "severe")
    q = lambda nets: quality_of(nets[0])
    assert q(severe) < 0.3 < q(mild) < 0.5
    with pytest.raises(ValueError):
        stale_networks("dropped", "weird")


def test_drift_is_gradual_and_dip_recovers():
    nets, ev = drift_networks()
    cfg = TimelineConfig(tuple(nets), "campus", events=ev)
    qs = [true_quality(true_network_at(cfg, "campus", t), cfg.qos) for t in (0, 450, 900)]
    assert qs[0] > qs[1] > qs[2] and qs[0] > 0.6 and qs[2] < 0.35
    nets, ev = dip_networks(30.0)
    cfg = TimelineConfig(tuple(nets), "campus", events=ev)
    q = lambda t: true_quality(true_network_at(cfg, "campus", t), cfg.qos)
    assert q(599) > 0.6 > 0.3 > q(610) and q(640) > 0.6


# ---------------- reporting metrics ----------------
def steps(on_best_flags, q_on):
    return [StepRecord(30.0 * i, "x", True, False, q_on[i], "best", 0.60, 0.0, 0.0) for i in range(len(q_on))]


def test_exact_vs_tolerance_accuracy_differ_in_near_tie():
    """On 'x' (true Q 0.57) while 'best' has 0.60: exact = 0 %, tolerance(0.05) = 100 %."""
    cfg = TimelineConfig(tuple(Network(n, n, -60.0, 10.0, 50.0, 1.0) for n in ("x", "best")), "x",
                         duration_s=90.0, step_s=30.0, event_times_s=())
    res = RunResult(steps([False] * 3, [0.57] * 3), [], 0)
    for s in res.steps:
        s.on_network = "x"
    m = compute_metrics(res, cfg)
    assert m["decision_accuracy_pct"] == 0.0 and m["decision_accuracy_tol_pct"] == 100.0


def test_no_events_gives_na_recovery_and_unrecovered():
    cfg = TimelineConfig((Network("x", "x", -60.0, 10.0, 50.0, 1.0),), "x", duration_s=60.0, step_s=30.0,
                         event_times_s=())
    res = RunResult(steps([True] * 2, [0.6, 0.6]), [], 0)
    m = compute_metrics(res, cfg)
    assert math.isnan(m["recovery_time_s"]) and math.isnan(m["unrecovered_events"])


def test_na_survives_summarise_as_nan_not_zero():
    from experiments.common import summarise
    raw = pd.DataFrame({"cond": ["a"] * 3, "algorithm": ["A: x"] * 3, "poor_time_pct": [1.0, 2.0, 3.0],
                        "num_switches": [0, 0, 0], "unnecessary_switches": [0, 0, 0],
                        "decision_accuracy_pct": [50.0] * 3, "decision_accuracy_tol_pct": [100.0] * 3,
                        "recovery_time_s": [math.nan] * 3, "unrecovered_events": [math.nan] * 3,
                        "interruption_total_s": [0.0] * 3, "probes_per_hour": [0.0] * 3})
    s = summarise(raw, ["cond"])
    assert math.isnan(s.loc[0, "recovery_time_s_mean"]) and math.isnan(s.loc[0, "recovery_time_s_std"])
    assert s.loc[0, "poor_time_pct_mean"] == pytest.approx(2.0)
