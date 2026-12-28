
from __future__ import annotations

import argparse
import os

import pandas as pd

from algorithms.connectwise import ConnectWiseParams
from algorithms.connectwise_scan import ConnectWiseScanAlgorithm
from algorithms.connectwise_soft_scan import ConnectWiseSoftScanAlgorithm
from experiments.cases import build_case
from experiments.common import (
    AlgSpec,
    BASE_SEED,
    CORE_METRICS,
    d_spec,
    run_grid,
    summarise,
)

CASES = [
    "dynamic",
    "drift",
    "dip30",
    "dip90",
    "stale:mild:dropped:30min",
    "stale:severe:dropped:2h",
    "stale:severe:unchanged:2h",
]

OUT_DIR = os.path.join("data", "results_scan_soft")


def scan_spec(key, name, threshold):
    def build(history, config):
        params = ConnectWiseParams(
            t_int_s=config.interruption_s,
            qos=config.qos,
        )
        return ConnectWiseScanAlgorithm(
            history=history,
            params=params,
            name=name,
            min_scan_evidence=threshold,
        )

    return AlgSpec(key, True, build)


def soft_scan_spec():
    def build(history, config):
        params = ConnectWiseParams(
            t_int_s=config.interruption_s,
            qos=config.qos,
        )
        return ConnectWiseSoftScanAlgorithm(
            history=history,
            params=params,
        )

    return AlgSpec(
        "DSOFT",
        True,
        build,
    )


def make_specs(_condition):
    return [
        d_spec("D", "D: ConnectWise"),
        scan_spec("DSCAN25", "D-Scan 0.25: Hard gate", 0.25),
        scan_spec("DSCAN60", "D-Scan 0.60: Hard gate", 0.60),
        soft_scan_spec(),
    ]


def calculate_paired_deltas(raw):
    comparisons = {
        "Soft - D": (
            "D-Scan Soft",
            "D: ConnectWise",
        ),
        "Soft - Hard 0.25": (
            "D-Scan Soft",
            "D-Scan 0.25: Hard gate",
        ),
        "Soft - Hard 0.60": (
            "D-Scan Soft",
            "D-Scan 0.60: Hard gate",
        ),
    }

    rows = []

    for metric in CORE_METRICS:
        pivot = raw.pivot_table(
            index=["case", "seed"],
            columns="algorithm",
            values=metric,
            aggfunc="first",
        )

        for comparison, (left, right) in comparisons.items():
            if left not in pivot.columns or right not in pivot.columns:
                continue

            paired = pivot[[left, right]].dropna()

            for (case, seed), values in paired.iterrows():
                rows.append({
                    "case": case,
                    "seed": seed,
                    "metric": metric,
                    "comparison": comparison,
                    "delta": values[left] - values[right],
                })

    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    if args.runs < 1:
        parser.error("--runs must be at least 1")

    conditions = [{"case": case} for case in CASES]

    print(f"Running {len(CASES)} cases x {args.runs} seeds x 4 algorithms")
    print("All algorithms receive identical scenario configurations and noise.")

    raw = run_grid(
        conditions=conditions,
        build_config=lambda condition, seed: build_case(
            condition["case"],
            seed,
        ),
        n_runs=args.runs,
        base_seed=BASE_SEED,
        specs_fn=make_specs,
    )

    summary = summarise(raw, ["case"])
    paired = calculate_paired_deltas(raw)

    if not paired.empty:
        paired_summary = (
            paired.groupby(["case", "metric", "comparison"])["delta"]
            .agg(["mean", "std", "count"])
            .reset_index()
        )
    else:
        paired_summary = pd.DataFrame()

    os.makedirs(OUT_DIR, exist_ok=True)

    raw.to_csv(
        os.path.join(OUT_DIR, "exp_scan_soft_raw.csv"),
        index=False,
    )
    summary.to_csv(
        os.path.join(OUT_DIR, "exp_scan_soft_summary.csv"),
        index=False,
    )
    paired.to_csv(
        os.path.join(OUT_DIR, "exp_scan_soft_paired_deltas.csv"),
        index=False,
    )
    paired_summary.to_csv(
        os.path.join(OUT_DIR, "exp_scan_soft_paired_summary.csv"),
        index=False,
    )

    print("\nExperiment completed.")
    print(f"Results saved in: {OUT_DIR}")
    print("\nMean paired deltas: Soft minus comparison")
    if not paired_summary.empty:
        print(
            paired_summary[
                ["case", "metric", "comparison", "mean", "count"]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    main()
