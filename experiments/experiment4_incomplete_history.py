"""Experiment 4 - Incomplete measurement history.

Same worlds as Experiment 2 ('dropped' / 'unchanged'), stored observations newest 10 min old, but the
number of stored observations per network is 0, 1, 2, 5 or 10. 100 runs per cell; SIMULATION only.
"""
from __future__ import annotations

from experiments.common import RESULTS_DIR, rng_for, run_grid, save, summarise
from simulation.experiment_scenarios import make_history_seeds, stale_networks
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig

N_OBS = [0, 1, 2, 5, 10]
GROUP = ["world", "n_obs"]


def build_config(cond, seed):
    now_nets, observed = stale_networks(cond["world"])
    seeds = make_history_seeds(observed, cond["n_obs"], 600.0, rng_for(seed))
    return TimelineConfig(tuple(now_nets), CAMPUS, history_seeds=seeds)


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    conds = [{"world": w, "n_obs": n} for w in ("dropped", "unchanged") for n in N_OBS]
    raw = run_grid(conds, build_config, n_runs)
    save(raw, summarise(raw, GROUP), "exp4_incomplete_history", out_dir)
    return raw


if __name__ == "__main__":
    run()
