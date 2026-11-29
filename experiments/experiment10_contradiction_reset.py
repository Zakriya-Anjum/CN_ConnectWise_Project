"""Experiment 10 - D-R (contradiction reset) EXTENSION, kept separate from original D.

Tested against: a step change (dynamic), gradual drift, temporary dips (30 s, 90 s) and measurement noise
(close contest, no true change -> any reset is a false alarm). Threshold d swept over {0.05, 0.10, 0.15, 0.25};
0.15 is the a-priori default. `reset_events` = how often history was reset per run (N/A for other algorithms).
Expectation to check, not assume: D-R should help on the step change and may HURT on dips and noise.
"""
from __future__ import annotations

from experiments.cases import build_case
from experiments.common import RESULTS_DIR, algorithm_specs, dr_spec, run_grid, save, summarise

DELTAS = [0.05, 0.10, 0.15, 0.25]
CASES = ["dynamic", "drift", "dip30", "dip90", "noise:medium", "noise:high"]
GROUP = ["case"]


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    raw = run_grid([{"case": c} for c in CASES], lambda c, s: build_case(c["case"], s), n_runs,
                   specs_fn=lambda c: algorithm_specs(keys=["C", "D", "D+P"]) + [dr_spec(d) for d in DELTAS])
    save(raw, summarise(raw, GROUP), "exp10_contradiction_reset", out_dir)
    return raw


if __name__ == "__main__":
    run()
