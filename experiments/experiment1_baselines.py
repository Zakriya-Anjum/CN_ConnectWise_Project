"""Experiment 1 - Basic baseline comparison (+ repeatability check).

Batch 1 scenarios 1 and 2 are run as 30-minute timelines for A, B, C, D, D0, D+P.
Stored history (for D variants): 5 observations per network, newest 5 min old, taken from the
same network state with small noise (std 0.03). SIMULATION only.
"""
from __future__ import annotations

import os

import pandas as pd

from experiments.common import (BASE_SEED, RESULTS_DIR, algorithm_specs, rng_for, run_grid, run_one,
                                save, summarise)
from simulation.experiment_scenarios import make_history_seeds
from simulation.network_generator import load_scenario
from simulation.timeline import TimelineConfig, generate_noise

GROUP = ["scenario"]


def build_config(cond, seed):
    sc = load_scenario(cond["scenario"])
    seeds = make_history_seeds(sc.networks, 5, 300.0, rng_for(seed))
    return TimelineConfig(tuple(sc.networks), sc.current_network_id, history_seeds=seeds)


def repeatability(seed: int = BASE_SEED) -> pd.DataFrame:
    """Run each algorithm twice with the same seed; traces and metrics must be identical."""
    rows = []
    for scenario in (1, 2):
        cfg = build_config({"scenario": scenario}, seed)
        noise = generate_noise(cfg, seed)
        for spec in algorithm_specs():
            n1, m1, r1, _ = run_one(spec, cfg, noise)
            _, m2, r2, _ = run_one(spec, cfg, generate_noise(cfg, seed))
            same = (m1.keys() == m2.keys() and all((a == b) or (a != a and b != b) for a, b in zip(m1.values(), m2.values()))) and [s.on_network for s in r1.steps] == [s.on_network for s in r2.steps]
            rows.append({"scenario": scenario, "algorithm": n1, "identical_on_rerun": same})
    return pd.DataFrame(rows)


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR) -> pd.DataFrame:
    raw = run_grid([{"scenario": 1}, {"scenario": 2}], build_config, n_runs)
    save(raw, summarise(raw, GROUP), "exp1_baselines", out_dir)
    repeatability().to_csv(os.path.join(out_dir, "exp1_repeatability.csv"), index=False)
    return raw


if __name__ == "__main__":
    run()
