"""Experiment 6 - Changing network conditions.

Start on a good Campus (Q~0.65). At 600 s Campus collapses; at 1200 s Library collapses (Hotspot stays
steady). Stored history (5 obs per network, newest 5 min old) describes the initial state. Recovery time
is measured after each collapse. Also saves one example trace (run 0) for plotting.
"""
from __future__ import annotations

import os

import pandas as pd

from experiments.common import (BASE_SEED, RESULTS_DIR, algorithm_specs, rng_for, run_grid, run_one,
                                save, summarise)
from simulation.experiment_scenarios import dynamic_networks, make_history_seeds
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig, generate_noise

GROUP = ["scenario"]


def build_config(cond, seed):
    nets, events = dynamic_networks()
    seeds = make_history_seeds(nets, 5, 300.0, rng_for(seed))
    return TimelineConfig(tuple(nets), CAMPUS, events=events, history_seeds=seeds,
                          event_times_s=(600.0, 1200.0))


def save_trace(out_dir: str, seed: int = BASE_SEED) -> None:
    cfg = build_config({}, seed)
    noise = generate_noise(cfg, seed)
    rows = []
    for spec in algorithm_specs():
        name, _, result, _ = run_one(spec, cfg, noise)
        rows += [{"algorithm": name, "t_s": s.t_s, "on_network": s.on_network, "true_q_on": s.true_q_on,
                  "best_q": s.best_q, "outage_s": s.outage_s, "switched": s.switched} for s in result.steps]
    pd.DataFrame(rows).to_csv(os.path.join(out_dir, "exp6_trace_seed0.csv"), index=False)


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    raw = run_grid([{"scenario": "dynamic"}], build_config, n_runs)
    save(raw, summarise(raw, GROUP), "exp6_changing_conditions", out_dir)
    os.makedirs(out_dir, exist_ok=True)
    save_trace(out_dir)
    return raw


if __name__ == "__main__":
    run()
