"""Tests for the timeline simulator, metrics and experiment plumbing (Batch 2)."""
import math

import pytest

from algorithms.fixed_priority import FixedPriorityAlgorithm
from algorithms.common import Network
from algorithms.rssi_hysteresis import RssiHysteresisAlgorithm
from simulation.metrics import compute_metrics, unnecessary_switch_count
from simulation.timeline import (ChangeEvent, RunResult, SwitchRecord, TimelineConfig, build_view,
                                 generate_noise, run_timeline, true_network_at, true_quality)
from simulation.experiment_scenarios import dynamic_networks, make_history_seeds, stale_networks
import random


def two_nets(cur_rssi=-70.0, alt_rssi=-50.0):
    return (Network("cur", "Cur", cur_rssi, 10.0, 90.0, 3.0), Network("alt", "Alt", alt_rssi, 60.0, 20.0, 0.5))


def cfg(**kw):
    base = dict(networks=two_nets(), initial_network_id="cur", duration_s=300.0, step_s=30.0,
                live_noise_rel=0.0, rssi_noise_db=0.0)
    base.update(kw)
    return TimelineConfig(**base)


def run(config, alg):
    return run_timeline(config, alg, generate_noise(config, 1))


# ---------------- ground truth / events ----------------
def test_change_event_applies_from_its_time():
    c = cfg(events=(ChangeEvent(100.0, "cur", {"throughput_mbps": 1.0}),))
    assert true_network_at(c, "cur", 99.0).throughput_mbps == 10.0
    assert true_network_at(c, "cur", 100.0).throughput_mbps == 1.0


def test_noise_is_deterministic_and_seed_dependent():
    c = cfg(live_noise_rel=0.1, rssi_noise_db=2.0)
    assert generate_noise(c, 5) == generate_noise(c, 5)
    assert generate_noise(c, 5) != generate_noise(c, 6)


def test_client_view_contains_live_for_current_only():
    c = cfg()
    states = {n.network_id: n for n in c.networks}
    v = build_view(states, generate_noise(c, 1)[0], "cur")
    assert v.live.network_id == "cur" and len(v.scan) == 2


# ---------------- run loop and metrics ----------------
def test_staying_on_poor_network_is_100_percent_poor():
    r = run(cfg(), FixedPriorityAlgorithm(["cur", "alt"]))
    m = compute_metrics(r, cfg())
    assert m["poor_time_pct"] == pytest.approx(100.0)
    assert m["num_switches"] == 0 and m["recovery_time_s"] == 300.0 and m["unrecovered_events"] == 1


def test_switch_causes_interruption_and_recovery():
    c = cfg(interruption_s=10.0)
    r = run(c, FixedPriorityAlgorithm(["alt", "cur"]))                 # switches to good 'alt' at t=0
    m = compute_metrics(r, c)
    assert m["num_switches"] == 1 and m["interruption_total_s"] == pytest.approx(10.0)
    assert m["poor_time_pct"] == pytest.approx(100 * 10.0 / 300.0)     # only the outage is poor
    assert m["recovery_time_s"] == pytest.approx(30.0)                 # first fully-good step is t=30
    assert m["decision_accuracy_pct"] == pytest.approx(100.0)          # 10 decision steps, all on the best network


def test_no_decisions_while_offline():
    c = cfg(interruption_s=90.0)
    r = run(c, FixedPriorityAlgorithm(["alt", "cur"]))
    # switch decided at t=0; offline for 90 s = steps at t=30 and t=60; decisions resume at t=90
    assert [s.decision_made for s in r.steps[:5]] == [True, False, False, True, True]


def test_probe_overhead_counts():
    c = cfg()
    assert compute_metrics(run(c, FixedPriorityAlgorithm(["cur"])), c)["probes_per_hour"] == 0.0     # A: none
    from algorithms.qos_baseline import QosBaselineAlgorithm
    assert compute_metrics(run(c, QosBaselineAlgorithm()), c)["probes_per_hour"] == pytest.approx(120.0)


def test_rssi_algorithm_switches_in_simulation():
    c = cfg()
    r = run(c, RssiHysteresisAlgorithm(5.0))
    assert [s.to_network for s in r.switches] == ["alt"]


def _result(switches):
    return RunResult(steps=[], switches=switches, probes=0)


def test_unnecessary_switch_reversal_within_5_minutes():
    c = cfg()
    sw = [SwitchRecord(0, "a", "b", 0.3, False), SwitchRecord(120, "b", "a", 0.3, False)]
    assert unnecessary_switch_count(_result(sw), c) == 1              # first one was reversed in 120 s
    sw_late = [SwitchRecord(0, "a", "b", 0.3, False), SwitchRecord(400, "b", "a", 0.3, False)]
    assert unnecessary_switch_count(_result(sw_late), c) == 0         # reversed only after 400 s


def test_unnecessary_switch_low_true_gain_and_forced_excluded():
    c = cfg()
    assert unnecessary_switch_count(_result([SwitchRecord(0, "a", "b", 0.02, False)]), c) == 1
    assert unnecessary_switch_count(_result([SwitchRecord(0, "a", "b", 0.30, False)]), c) == 0
    assert unnecessary_switch_count(_result([SwitchRecord(0, "a", "b", -0.5, True)]), c) == 0   # forced


def test_whole_run_is_deterministic():
    c = cfg(live_noise_rel=0.1, rssi_noise_db=3.0)
    m1 = compute_metrics(run(c, RssiHysteresisAlgorithm(5.0)), c)
    m2 = compute_metrics(run(c, RssiHysteresisAlgorithm(5.0)), c)
    assert m1 == m2


# ---------------- experiment scenario helpers ----------------
def test_history_seed_generation_is_reproducible_and_valid():
    _, observed = stale_networks("dropped")
    a = make_history_seeds(observed, 5, 300.0, random.Random(1))
    b = make_history_seeds(observed, 5, 300.0, random.Random(1))
    assert a == b and len(a) == 15 and all(0.0 <= s.quality <= 1.0 for s in a)
    assert make_history_seeds(observed, 0, 300.0, random.Random(1)) == ()


def test_stale_world_library_is_worse_when_dropped():
    dropped, _ = stale_networks("dropped")
    unchanged, _ = stale_networks("unchanged")
    q = lambda nets: true_quality(next(n for n in nets if n.network_id == "library"), cfg().qos)
    assert q(dropped) < 0.5 < q(unchanged)
    with pytest.raises(ValueError):
        stale_networks("bogus")


def test_dynamic_scenario_events_degrade_networks():
    nets, events = dynamic_networks()
    c = TimelineConfig(tuple(nets), "campus", events=events)
    before = true_quality(true_network_at(c, "campus", 0), c.qos)
    after = true_quality(true_network_at(c, "campus", 700), c.qos)
    assert before > 0.5 > after
