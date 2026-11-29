"""Run every experiment, write CSVs to data/results/ and a human-readable summary.txt.

    python -m experiments.run_all                     # primary 100 runs/cell, sensitivity grids 50 runs/cell
    python -m experiments.run_all --runs 20 --sens-runs 10
    python -m experiments.run_all --only 5 7          # run selected experiments (summary uses whatever exists)
Then:  python -m visualization.generate_graphs
All numbers come from SIMULATION, not real Wi-Fi measurements.
"""
import argparse
import os
import time

import pandas as pd

from experiments import (experiment1_baselines, experiment2_stale_history, experiment3_noisy_observations,
                         experiment4_incomplete_history, experiment5_switching_cost,
                         experiment6_changing_conditions, experiment7_sensitivity_tau_k,
                         experiment8_prior_sensitivity, experiment9_logging_policy,
                         experiment10_contradiction_reset)
from experiments.common import BASE_SEED, RESULTS_DIR

# (number, file prefix, module, kind)  kind: primary = --runs, sens = --sens-runs
EXPERIMENTS = [(1, "exp1_baselines", experiment1_baselines, "primary"),
               (2, "exp2_stale_history", experiment2_stale_history, "primary"),
               (3, "exp3_noisy_observations", experiment3_noisy_observations, "primary"),
               (4, "exp4_incomplete_history", experiment4_incomplete_history, "primary"),
               (5, "exp5_switching_cost", experiment5_switching_cost, "primary"),
               (6, "exp6_changing_conditions", experiment6_changing_conditions, "primary"),
               (7, "exp7_sensitivity_tau_k", experiment7_sensitivity_tau_k, "sens"),
               (8, "exp8_prior_sensitivity", experiment8_prior_sensitivity, "sens"),
               (9, "exp9_logging_policy", experiment9_logging_policy, "sens"),
               (10, "exp10_contradiction_reset", experiment10_contradiction_reset, "primary")]
REPORT_COLS = [("poor_time_pct_mean", "poor%"), ("decision_accuracy_pct_mean", "acc_exact%"),
               ("decision_accuracy_tol_pct_mean", "acc_tol%"), ("unnecessary_switches_mean", "unnec"),
               ("recovery_time_s_mean", "recov_s"), ("unrecovered_events_mean", "unrecov"),
               ("interruption_total_s_mean", "interrupt_s"), ("probes_per_hour_mean", "probes/h"),
               ("reset_events_mean", "resets")]
HEADER = """ConnectWise - simulation results summary
SIMULATED data (illustrative networks), not real Wi-Fi measurements. Base seed {seed}; {runs} runs per cell
(primary experiments) and {sruns} runs per cell (sensitivity experiments 7-9).
Original Algorithm D: Stage 1 equations and default parameters unchanged (tau 30 min, n0 1, k 0.2, M0 0.05, T_hold 600 s).
History logging: default policy per_visit (one stored observation per network visit). The ORIGINAL Batch 2
results (every probe stored) are kept in data/results_batch2_original/ for comparison.
Experiment 9 compares the logging policies directly.

How to read the columns (means over runs; 'N/A' = not applicable, empty cell in the CSV files)
  poor%        % of time offline during a switch or on a network whose TRUE Q is below 0.5
  acc_exact%   EXACT decision accuracy: % of decisions where the network we are on is the ground-truth best.
               Strict: with two nearly equal networks, correctly staying on the second-best counts as a miss.
  acc_tol%     TOLERANCE accuracy: % of decisions where our network's true Q is within 0.05 of the best.
               Use it when differences are within noise (Exp. 3); exact accuracy is the stricter companion.
  unnec        unnecessary switches per run (reversed within 5 min, or true gain < 0.05; forced switches excluded)
  recov_s      mean recovery time after the defined events (N/A if the experiment defines no events)
  unrecov      events never recovered from before the end of the run (N/A if no events)
  interrupt_s  seconds offline caused by switching;  probes/h live probes of the connected link per hour
  resets       D-R only: history resets per run
Algorithm keys: A fixed priority | B RSSI+hysteresis | C QoS baseline | D ConnectWise (proposed, unchanged)
  D0 no-decay ablation | D+P persistence extension | DR-x contradiction-reset extension (threshold x)
"""


def _cond_cols(summ):
    return list(summ.columns[: list(summ.columns).index("algorithm")])


def table(summ: pd.DataFrame) -> str:
    cond = _cond_cols(summ)
    df = summ.copy()
    df["alg"] = df["algorithm"].str.split(":").str[0]
    cols = [(c, n) for c, n in REPORT_COLS if c in df.columns and df[c].notna().any()
            or c in ("recovery_time_s_mean", "unrecovered_events_mean")]
    out = df[cond + ["alg"]].join(df[[c for c, _ in cols]].round(2)).rename(columns=dict(cols))
    return out.to_string(index=False, na_rep="N/A")


def pivot_section(title, summ, index, columns, value, note="", alg=None):
    df = summ.copy()
    df["alg"] = df["algorithm"].str.split(":").str[0]
    if alg is not None:
        df = df[df["alg"] == alg]
    pv = df.pivot_table(index=index, columns=columns, values=value, aggfunc="mean", dropna=False).round(1)
    return f"{title}\n{note}\n{pv.to_string(na_rep='N/A')}\n"


def criterion_table(out_dir: str) -> str:
    """Proposal success test: D beats C only if it has FEWER unnecessary switches AND not more than 10 % extra
    poor time (relative reading: poor_D <= 1.10*poor_C; absolute reading: +10 percentage points). 'vacuous' =
    D never switched, so 'fewer switches' is trivially true and says nothing about quality."""
    rows = []
    for num, name, _, _ in EXPERIMENTS[:6]:
        path = os.path.join(out_dir, f"{name}_summary.csv")
        if not os.path.exists(path):
            continue
        summ = pd.read_csv(path)
        keys = _cond_cols(summ)
        for cond, grp in summ.groupby(keys, sort=False, dropna=False):
            cond = cond if isinstance(cond, tuple) else (cond,)
            c, d = (grp[grp["algorithm"].str.startswith(p)].iloc[0] for p in ("C:", "D:"))
            fewer = d["unnecessary_switches_mean"] < c["unnecessary_switches_mean"]
            vac = d["num_switches_mean"] == 0
            rel = d["poor_time_pct_mean"] <= 1.10 * c["poor_time_pct_mean"] + 1e-9
            ab = d["poor_time_pct_mean"] - c["poor_time_pct_mean"] <= 10.0
            rows.append({"exp": num, "condition": "/".join(str(x) for x in cond),
                         "unnec_C": c["unnecessary_switches_mean"], "unnec_D": d["unnecessary_switches_mean"],
                         "poor_C": c["poor_time_pct_mean"], "poor_D": d["poor_time_pct_mean"],
                         "D_switches": d["num_switches_mean"], "fewer_unnec": fewer, "vacuous": vac,
                         "met_rel": fewer and rel, "met_abs": fewer and ab,
                         "met_rel_nonvacuous": fewer and rel and not vac})
    t = pd.DataFrame(rows)
    t.to_csv(os.path.join(out_dir, "criterion_D_vs_C.csv"), index=False)
    n = len(t)
    return ("== Proposal success criterion, D vs C (experiments 1-6; means over runs) ==\n" + t.round(2).to_string(index=False)
            + f"\nmet (relative reading): {int(t.met_rel.sum())}/{n};  met (absolute reading): {int(t.met_abs.sum())}/{n};  "
              f"met AND non-vacuous (D actually switched): {int(t.met_rel_nonvacuous.sum())}/{n}")


def write_summary(out_dir: str, n_runs: int, sens_runs: int) -> str:
    lines = [HEADER.format(seed=BASE_SEED, runs=n_runs, sruns=sens_runs)]
    for num, name, _, _ in EXPERIMENTS:
        path = os.path.join(out_dir, f"{name}_summary.csv")
        if not os.path.exists(path):
            continue
        summ = pd.read_csv(path)
        if num == 7:
            lines.append(pivot_section(f"== {name}: poor-connection % of D by (geometry, world, age) x (tau min, k) ==", summ,
                                       ["geometry", "world", "age_label"], ["tau_minutes", "k"], "poor_time_pct_mean",
                                       "tau=30,k=0.2 is the ORIGINAL default. Full metrics are in the CSV.", alg="D"))
            continue
        if num == 5:
            be = os.path.join(out_dir, "exp5_analytic_breakeven.csv")
            lines.append(f"== {name} (means over runs; T_hold 1800 s = scenario-matched session-length reference, 600 s = proposal default; "
                         f"T_int 90 s = stress case) ==\n{table(summ)}\n")
            for alg_key in ("D", "C"):
                lines.append(pivot_section(f"   {alg_key}: poor-connection % by T_hold (rows) x T_int (columns)", summ,
                                           ["t_hold_s"], ["t_int_s"], "poor_time_pct_mean",
                                           "(C does not use T_hold; B behaves like C here)" if alg_key == "C" else "", alg=alg_key))
            if os.path.exists(be):
                lines.append("   Analytic break-even (from scenario Q values, not simulated):\n"
                             + pd.read_csv(be).to_string(index=False) + "\n")
            continue
        lines.append(f"== {name} (means over runs) ==\n{table(summ)}\n")
    lines.append(criterion_table(out_dir) + "\n")
    text = "\n".join(lines)
    with open(os.path.join(out_dir, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def run_all(n_runs: int = 100, sens_runs: int = 50, out_dir: str = RESULTS_DIR, only=None) -> None:
    os.makedirs(out_dir, exist_ok=True)
    for num, name, module, kind in EXPERIMENTS:
        if only and num not in only:
            continue
        start = time.time()
        module.run(n_runs if kind == "primary" else sens_runs, out_dir)
        print(f"[done] exp{num} {name}  ({time.time() - start:.1f} s)", flush=True)
    print()
    write_summary(out_dir, n_runs, sens_runs)
    print(f"CSV files and summary.txt are in: {out_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run all ConnectWise experiments")
    parser.add_argument("--runs", type=int, default=100, help="runs per cell, primary experiments (default 100)")
    parser.add_argument("--sens-runs", type=int, default=50, help="runs per cell, sensitivity experiments 7-9 (default 50)")
    parser.add_argument("--only", type=int, nargs="*", help="experiment numbers to run, e.g. --only 5 7")
    parser.add_argument("--out", default=RESULTS_DIR, help="output directory")
    args = parser.parse_args()
    run_all(args.runs, args.sens_runs, args.out, args.only)
