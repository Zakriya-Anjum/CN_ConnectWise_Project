"""Experiment 9 - Observation-logging policy sensitivity.

Compares what the client STORES: per_visit (default), interval (300 s), every_probe (original Batch 2).
Only history-using algorithms (D, D0, D+P) are affected; C is the reference.
"""
from __future__ import annotations

from dataclasses import replace

from experiments.cases import build_case
from experiments.common import RESULTS_DIR, algorithm_specs, run_grid, save, summarise
from simulation.logging_policy import LoggingConfig

POLICIES = ["per_visit", "interval", "every_probe"]
CASES = ["stale:mild:dropped:5min", "stale:mild:unchanged:5min", "noise:high", "dynamic"]
GROUP = ["case", "policy"]


def run(n_runs: int = 50, out_dir: str = RESULTS_DIR):
    conds = [{"case": c, "policy": p} for c in CASES for p in POLICIES]
    raw = run_grid(conds, lambda c, s: replace(build_case(c["case"], s), logging=LoggingConfig(policy=c["policy"])),
                   n_runs, specs_fn=lambda c: algorithm_specs(keys=["C", "D", "D0", "D+P"]))
    save(raw, summarise(raw, GROUP), "exp9_logging_policy", out_dir)
    return raw


if __name__ == "__main__":
    run()
