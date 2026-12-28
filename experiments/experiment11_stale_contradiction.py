"""Experiment 11 - Contradiction reset under stale-history conditions.

Compare original D against D-R at two reset thresholds.
Tests whether contradiction reset helps when historical measurements
are genuinely misleading, without harming unchanged networks.
"""

from __future__ import annotations

from experiments.cases import build_case
from experiments.common import (
    RESULTS_DIR,
    algorithm_specs,
    dr_spec,
    run_grid,
    save,
    summarise,
)

CASES = [
    "stale:mild:dropped:30min",
    "stale:mild:unchanged:30min",
    "stale:severe:dropped:30min",
    "stale:severe:unchanged:30min",
    "stale:mild:dropped:2h",
    "stale:mild:unchanged:2h",
    "stale:severe:dropped:2h",
    "stale:severe:unchanged:2h",
]


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    conditions = [{"case": case} for case in CASES]

    raw = run_grid(
        conditions,
        lambda condition, seed: build_case(condition["case"], seed),
        n_runs,
        specs_fn=lambda condition: (
            algorithm_specs(keys=["D"])
            + [dr_spec(0.15), dr_spec(0.25)]
        ),
    )

    summary = summarise(raw, ["case"])

    save(
        raw,
        summary,
        "exp11_stale_contradiction",
        out_dir,
    )

    return raw


if __name__ == "__main__":
    run()