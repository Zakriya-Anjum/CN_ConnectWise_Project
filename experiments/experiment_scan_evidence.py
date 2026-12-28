
"""Paired comparison of original Algorithm D and D-Scan.

Pilot:
    python -m experiments.experiment_scan_evidence --runs 5

Larger evaluation:
    python -m experiments.experiment_scan_evidence --runs 50

Outputs are isolated in data/results_scan_evidence/.
The same scenario, seed, generated measurement noise, and seeded
history are used for D and every D-Scan threshold in each run.
"""
from __future__ import annotations

import argparse
import os

import pandas as pd

from algorithms.connectwise import ConnectWiseParams
from algorithms.connectwise_scan import ConnectWiseScanAlgorithm
from experiments.cases import build_case
from experiments.common import (
    AlgSpec,
    BASE_SEED,
    d_spec,
    run_grid,
    save,
    summarise,
)
from simulation.timeline import TimelineConfig


DEFAULT_CASES = [
    "dynamic",
    "drift",
    "dip30",
    "dip90",
    "stale:mild:dropped:30min",
    "stale:severe:dropped:2h",
    "stale:severe:unchanged:2h",
]

DEFAULT_THRESHOLDS = [0.10, 0.25, 0.40, 0.60]

OUT_DIR = os.path.join("data", "results_scan_evidence")

DELTA_METRICS = [
    "poor_time_pct",
    "num_switches",
    "unnecessary_switches",
    "decision_accuracy_pct",
    "decision_accuracy_tol_pct",
    "recovery_time_s",
    "unrecovered_events",
    "interruption_total_s",
    "probes_per_hour",
]


def make_specs(thresholds: list[float]) -> list[AlgSpec]:
    # Original Algorithm D remains unchanged.
    specs = [d_spec("D", "D: ConnectWise")]

    for threshold in thresholds:
        label = f"D-Scan-{threshold:.2f}"

        def build(history, cfg: TimelineConfig, t=threshold):
            params = ConnectWiseParams(
                t_int_s=cfg.interruption_s,
                qos=cfg.qos,
            )

            return ConnectWiseScanAlgorithm(
                history=history,
                params=params,
                name=f"D-Scan (threshold={t:.2f})",
                min_scan_evidence=t,
            )

        specs.append(AlgSpec(label, True, build))

    return specs


def paired_deltas(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate per-seed D-Scan minus D differences."""
    rows = []

    for case in raw["case"].drop_duplicates():
        subset = raw[raw["case"] == case]

        baseline = subset[
            subset["algorithm"] == "D: ConnectWise"
        ].set_index("seed")

        for algorithm in subset["algorithm"].drop_duplicates():
            if not algorithm.startswith("D-Scan"):
                continue

            candidate = subset[
                subset["algorithm"] == algorithm
            ].set_index("seed")

            common_seeds = baseline.index.intersection(candidate.index)

            threshold = float(
                algorithm.rsplit("=", 1)[1].rstrip(")")
            )

            for seed in common_seeds:
                row = {
                    "case": case,
                    "seed": int(seed),
                    "threshold": threshold,
                }

                for metric in DELTA_METRICS:
                    row[f"{metric}_delta"] = (
                        candidate.loc[seed, metric]
                        - baseline.loc[seed, metric]
                    )

                rows.append(row)

    paired = pd.DataFrame(rows)

    if paired.empty:
        return paired, paired

    metric_cols = [f"{m}_delta" for m in DELTA_METRICS]

    grouped = paired.groupby(
        ["case", "threshold"], sort=False
    )[metric_cols]

    means = grouped.mean().add_suffix("_mean")
    stds = grouped.std(ddof=1).add_suffix("_std")
    counts = grouped.size().rename("n_runs")

    summary = means.join(stds).join(counts).reset_index()

    for metric in DELTA_METRICS:
        col = f"{metric}_delta"

        summary[f"{col}_ci95"] = (
            1.96
            * summary[f"{col}_std"].fillna(0.0)
            / summary["n_runs"] ** 0.5
        )

    return paired, summary


def run(
    n_runs: int,
    out_dir: str,
    cases: list[str],
    thresholds: list[float],
) -> None:

    if n_runs < 1:
        raise ValueError("--runs must be at least 1")

    if not thresholds or any(
        not 0.0 <= t <= 1.0 for t in thresholds
    ):
        raise ValueError(
            "thresholds must be a non-empty list in [0, 1]"
        )

    conditions = [{"case": case} for case in cases]

    raw = run_grid(
        conditions=conditions,
        build_config=lambda cond, seed: build_case(
            cond["case"], seed
        ),
        n_runs=n_runs,
        base_seed=BASE_SEED,
        specs_fn=lambda _cond: make_specs(thresholds),
    )

    summary = summarise(raw, ["case"])

    save(
        raw,
        summary,
        "exp_scan_evidence",
        out_dir,
    )

    paired, paired_summary = paired_deltas(raw)

    os.makedirs(out_dir, exist_ok=True)

    paired.to_csv(
        os.path.join(
            out_dir,
            "exp_scan_evidence_paired_deltas.csv",
        ),
        index=False,
    )

    paired_summary.to_csv(
        os.path.join(
            out_dir,
            "exp_scan_evidence_paired_summary.csv",
        ),
        index=False,
    )

    print(f"Completed {len(cases)} cases x {n_runs} seeds.")
    print(f"Thresholds: {thresholds}")
    print(f"Results saved in: {out_dir}")

    print(
        "\nMean paired deltas "
        "(D-Scan minus D; negative is better for cost metrics):"
    )

    display_cols = [
        "case",
        "threshold",
        "poor_time_pct_delta_mean",
        "unnecessary_switches_delta_mean",
        "num_switches_delta_mean",
        "decision_accuracy_pct_delta_mean",
        "recovery_time_s_delta_mean",
    ]

    print(
        paired_summary[display_cols]
        .round(3)
        .to_string(index=False)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--runs",
        type=int,
        default=5,
        help="paired seeds per case (default: 5)",
    )

    parser.add_argument(
        "--out",
        default=OUT_DIR,
        help="isolated output directory",
    )

    parser.add_argument(
        "--cases",
        nargs="+",
        default=DEFAULT_CASES,
    )

    parser.add_argument(
        "--thresholds",
        nargs="+",
        type=float,
        default=DEFAULT_THRESHOLDS,
    )

    args = parser.parse_args()

    run(
        args.runs,
        args.out,
        args.cases,
        args.thresholds,
    )
