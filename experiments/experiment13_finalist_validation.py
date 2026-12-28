
from experiments.cases import build_case
from experiments.common import (
    RESULTS_DIR, algorithm_specs, d_spec,
    run_grid, save, summarise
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

def specs_for_case(_):
    return (
        algorithm_specs(keys=["D"])
        + [
            d_spec("K010", "D-K010", overrides={"k": 0.10}),
            d_spec("TAU60", "D-TAU60", overrides={"tau_minutes": 60.0}),
            d_spec(
                "TAU15_K010",
                "D-TAU15_K010",
                overrides={"tau_minutes": 15.0, "k": 0.10},
            ),
        ]
    )

def run(n_runs=100):
    conditions = [{"case": c} for c in CASES]

    raw = run_grid(
        conditions,
        lambda c, seed: build_case(c["case"], seed),
        n_runs,
        specs_fn=specs_for_case,
    )

    summary = summarise(raw, ["case"])

    save(raw, summary, "exp13_finalist_validation", RESULTS_DIR)

    print("\nFINALIST VALIDATION COMPLETE")
    print(summary[
        [
            "case", "algorithm",
            "poor_time_pct_mean",
            "num_switches_mean",
            "unnecessary_switches_mean",
            "decision_accuracy_pct_mean",
            "recovery_time_s_mean",
        ]
    ].to_string(index=False))

    return raw, summary

if __name__ == "__main__":
    run()
