"""Experiment 2 - Stale measurement history.

Stored observations (5 per network, newest aged 5 min, 30 min, 2 h, 6 h, 24 h) were taken when the
Library was good (Q~0.76). Two worlds: 'dropped' (Library has since collapsed to Q~0.32) and
'unchanged' (Library still good). Current network (Campus) is poor, Hotspot is steady.
100 runs per cell; SIMULATION only.
"""
from __future__ import annotations

from experiments.common import RESULTS_DIR, rng_for, run_grid, save, summarise
from simulation.experiment_scenarios import make_history_seeds, stale_networks
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig

AGES_S = {"5min": 300.0, "30min": 1800.0, "2h": 7200.0, "6h": 21600.0, "24h": 86400.0}
GROUP = ["world", "age_label"]


def build_config(cond, seed):
    now_nets, observed = stale_networks(cond["world"])
    seeds = make_history_seeds(observed, 5, AGES_S[cond["age_label"]], rng_for(seed))
    return TimelineConfig(tuple(now_nets), CAMPUS, history_seeds=seeds)


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    conds = [{"world": w, "age_label": a} for w in ("dropped", "unchanged") for a in AGES_S]
    raw = run_grid(conds, build_config, n_runs)
    save(raw, summarise(raw, GROUP), "exp2_stale_history", out_dir)
    return raw


if __name__ == "__main__":
    run()
