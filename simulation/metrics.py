"""Evaluation metrics computed from a RunResult (all ground truth is used here only).

Definitions
-----------
poor_time_pct            100 * (seconds offline during a switch + seconds on a network whose TRUE Q
                         is below poor_threshold) / duration.
num_switches             number of switches performed.
unnecessary_switches     switches that (a) were reversed by the next switch within reversal_window_s
                         (default 300 s), or (b) had a TRUE gain Q(new)-Q(old) below min_gain
                         (default 0.05 = M0). Forced switches (old network unavailable) are excluded.
decision_accuracy_pct    EXACT accuracy: % of decision steps where the network we are on after the decision is
                         the ground-truth best available network. Strict: when two networks are nearly equal,
                         correctly staying put on the second-best counts as a miss.
decision_accuracy_tol_pct  TOLERANCE accuracy: % of decision steps where the true Q of our network is within
                         tolerance_q (0.05) of the best network's true Q. Use it when differences are within
                         noise (e.g. Experiment 3); exact accuracy is the stricter companion.
recovery_time_s          mean over event_times_s of (first step at/after the event where we are on a
                         network with true Q >= poor_threshold and not offline) - event time; 0 if
                         already good; if never, the remaining run time (censored, see unrecovered_events).
unrecovered_events       number of events never recovered from before the run ended.
                         recovery_time_s and unrecovered_events are N/A (NaN in CSV, 'N/A' in reports) when the
                         experiment defines no events.
interruption_total_s     total seconds offline caused by switching.
probes_per_hour          live probes of the connected link per simulated hour (A and B use none).
"""
from __future__ import annotations

import math
from typing import Dict

from simulation.timeline import RunResult, TimelineConfig


def unnecessary_switch_count(result: RunResult, config: TimelineConfig) -> int:
    count = 0
    sw = result.switches
    for i, s in enumerate(sw):
        if s.forced:
            continue
        reversed_soon = (i + 1 < len(sw) and sw[i + 1].from_network == s.to_network
                         and sw[i + 1].to_network == s.from_network
                         and sw[i + 1].t_s - s.t_s <= config.reversal_window_s)
        if reversed_soon or s.true_gain < config.min_gain:
            count += 1
    return count


def recovery_times(result: RunResult, config: TimelineConfig):
    """Return (mean recovery time over events, number of unrecovered events)."""
    times, unrecovered = [], 0
    for ev in config.event_times_s:
        found = next((s.t_s for s in result.steps
                      if s.t_s >= ev and s.outage_s == 0 and s.true_q_on >= config.poor_threshold), None)
        if found is None:
            times.append(config.duration_s - ev)
            unrecovered += 1
        else:
            times.append(found - ev)
    if not times:                      # no events defined -> not applicable
        return math.nan, math.nan
    return sum(times) / len(times), unrecovered


def compute_metrics(result: RunResult, config: TimelineConfig) -> Dict[str, float]:
    decisions = [s for s in result.steps if s.decision_made]
    n_dec = len(decisions)
    exact = sum(1 for s in decisions if s.on_network == s.best_network)
    tol = sum(1 for s in decisions if s.true_q_on >= s.best_q - config.tolerance_q)
    rec, unrec = recovery_times(result, config)
    hours = config.duration_s / 3600.0
    return {
        "poor_time_pct": 100.0 * sum(s.poor_s for s in result.steps) / config.duration_s,
        "num_switches": len(result.switches),
        "unnecessary_switches": unnecessary_switch_count(result, config),
        "decision_accuracy_pct": 100.0 * exact / n_dec if n_dec else math.nan,
        "decision_accuracy_tol_pct": 100.0 * tol / n_dec if n_dec else math.nan,
        "recovery_time_s": rec,
        "unrecovered_events": unrec,
        "interruption_total_s": sum(s.outage_s for s in result.steps),
        "probes_per_hour": result.probes / hours,
    }
