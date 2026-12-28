
"""Experiment 12: controlled parameter screen for original Algorithm D.

Original D is the baseline. Nine configurations vary one parameter at a
time. No changes are made to the Algorithm D implementation.
"""
from __future__ import annotations

from experiments.cases import build_case
from experiments.common import (
    RESULTS_DIR,
    algorithm_specs,
    d_spec,
    run_grid,
    save,
    summarise,
)

CASES = [
    "dynamic",
    "drift",
    "dip90",
    "noise:low",
    "noise:high",
    "stale:severe:dropped:30min",
    "stale:severe:unchanged:30min",
    "stale:severe:dropped:2h",
]

# Nine one-parameter-at-a-time configurations.
VARIANTS = [
    ("TAU15", {"tau_minutes": 15.0}),
    ("TAU60", {"tau_minutes": 60.0}),
    ("K010", {"k": 0.10}),
    ("K030", {"k": 0.30}),
    ("N005", {"n0": 0.5}),
    ("N020", {"n0": 2.0}),
    ("TAU15_K010", {"tau_minutes": 15.0, "k": 0.10}),
    ("TAU60_K030", {"tau_minutes": 60.0, "k": 0.30}),
    ("TAU30_N020", {"tau_minutes": 30.0, "n0": 2.0}),
]

GROUP = ["case"]


def specs_for_case(_condition):
    specs = algorithm_specs(keys=["D"])

    for key, overrides in VARIANTS:
        specs.append(
            d_spec(
                key,
                f"D-{key}",
                overrides=overrides,
            )
        )

    return specs


def run(n_runs: int = 30, out_dir: str = RESULTS_DIR):
    conditions = [{"case": case} for case in CASES]

    raw = run_grid(
        conditions,
        lambda condition, seed: build_case(condition["case"], seed),
        n_runs,
        specs_fn=specs_for_case,
    )

    summary = summarise(raw, GROUP)

    save(
        raw,
        summary,
        "exp12_parameter_screen",
        out_dir,
    )

    print("\nExperiment 12 complete.")
    print(f"Runs per case/configuration: {n_runs}")
    print(f"Cases: {len(CASES)}")
    print(f"Configurations including baseline: {len(VARIANTS) + 1}")
    print("\nMean poor-time results:")
    print(
        summary[
            ["case", "algorithm", "poor_time_pct_mean",
             "num_switches_mean", "decision_accuracy_pct_mean",
             "recovery_time_s_mean"]
        ].to_string(index=False)
    )

    return raw, summary


if __name__ == "__main__":
    run()
