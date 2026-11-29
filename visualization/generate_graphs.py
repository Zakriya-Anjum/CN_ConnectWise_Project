"""Generate figures from the CSV files in data/results/ into data/results/graphs/.

    python -m visualization.generate_graphs

Experiment figures show SIMULATED results (mean over runs, 95 % CI error bars where available).
fig0 is an analytic illustration of the model equations (no simulation involved).
Metrics that are N/A (e.g. recovery time when no events are defined) are simply not drawn.
"""
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from experiments.common import RESULTS_DIR

BASE_COLORS = {"A": "#7f7f7f", "B": "#1f77b4", "C": "#ff7f0e", "D": "#d62728", "D0": "#9467bd", "D+P": "#2ca02c",
               "DR": "#8c564b"}
EXTRA = ["#17becf", "#bcbd22", "#e377c2", "#393b79", "#637939", "#8c6d31"]


def color(alg, _cache={}):
    if alg in BASE_COLORS:
        return BASE_COLORS[alg]
    return _cache.setdefault(alg, EXTRA[len(_cache) % len(EXTRA)])


def load(name, out_dir):
    df = pd.read_csv(os.path.join(out_dir, f"{name}_summary.csv"))
    df["alg"] = df["algorithm"].str.split(":").str[0]
    return df


def algs_in(df, order=None):
    present = list(dict.fromkeys(df["alg"]))
    base = [a for a in (order or ["A", "B", "C", "D", "D0", "D+P"]) if a in present]
    return base + [a for a in present if a not in base]


def grouped_bars(ax, df, cat_col, metric, title, ylabel, algs=None):
    algs = algs or algs_in(df)
    cats = list(dict.fromkeys(df[cat_col].astype(str)))
    width = 0.8 / len(algs)
    for i, alg in enumerate(algs):
        sub = df[df["alg"] == alg].copy()
        sub[cat_col] = sub[cat_col].astype(str)
        sub = sub.drop_duplicates(cat_col).set_index(cat_col).reindex(cats)
        ci = sub[metric + "_ci95"] if metric + "_ci95" in sub else None
        ax.bar(np.arange(len(cats)) + i * width, sub[metric + "_mean"], width, yerr=ci, label=alg,
               color=color(alg), capsize=2)
    ax.set_xticks(np.arange(len(cats)) + 0.4 - width / 2)
    ax.set_xticklabels(cats, rotation=0 if len(cats) < 5 else 25, ha="center" if len(cats) < 5 else "right", fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.3)


def lines(ax, df, x_col, metric, title, ylabel):
    xs = list(dict.fromkeys(df[x_col].astype(str)))
    for alg in algs_in(df):
        sub = df[df["alg"] == alg].copy()
        sub[x_col] = sub[x_col].astype(str)
        sub = sub.drop_duplicates(x_col).set_index(x_col).reindex(xs)
        ax.errorbar(range(len(xs)), sub[metric + "_mean"], yerr=sub[metric + "_ci95"], marker="o", ms=4,
                    label=alg, color=color(alg), capsize=2, alpha=0.9)
    ax.set_xticks(range(len(xs)))
    ax.set_xticklabels(xs)
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.3)


def save(fig, out_dir, name):
    fig.tight_layout()
    path = os.path.join(out_dir, "graphs", name)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("saved", path)


def fig0_model(out_dir):
    ages = np.linspace(0, 6 * 3600, 400)
    tau = 1800.0
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    axes[0].plot(ages / 60, np.exp(-ages / tau), color="#d62728")
    axes[0].set_title("Age-decay weight w = exp(-a/tau), tau = 30 min", fontsize=10)
    axes[0].set_xlabel("observation age (minutes)"); axes[0].set_ylabel("weight")
    for n in (1, 3, 5):
        axes[1].plot(ages / 60, [n * math.exp(-a / tau) / (n * math.exp(-a / tau) + 1) for a in ages], label=f"{n} observation(s)")
    axes[1].set_title("Confidence C = n_c/(n_c+n0), n0 = 1", fontsize=10)
    axes[1].set_xlabel("age of observations (minutes)"); axes[1].set_ylabel("confidence"); axes[1].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.suptitle("Model illustration (equations only, not simulation results)", fontsize=9)
    save(fig, out_dir, "fig0_model_decay_confidence.png")


def fig1(out_dir):
    df = load("exp1_baselines", out_dir)
    fig, axes = plt.subplots(1, 3, figsize=(15, 3.8))
    grouped_bars(axes[0], df, "scenario", "poor_time_pct", "Exp 1: poor-connection time (simulation)", "% of time")
    grouped_bars(axes[1], df, "scenario", "decision_accuracy_pct", "Exp 1: EXACT decision accuracy", "% of decisions")
    grouped_bars(axes[2], df, "scenario", "decision_accuracy_tol_pct", "Exp 1: TOLERANCE accuracy (within 0.05 Q)", "% of decisions")
    for ax in axes: ax.set_xlabel("Batch 1 scenario")
    axes[2].legend(ncol=3, fontsize=8)
    save(fig, out_dir, "fig1_exp1_baselines.png")


def fig2(out_dir):
    df = load("exp2_stale_history", out_dir)
    for metric, ylabel, fname in [("poor_time_pct", "poor-connection time (%)", "fig2a_exp2_poor_time.png"),
                                  ("decision_accuracy_pct", "exact decision accuracy (%)", "fig2b_exp2_accuracy.png"),
                                  ("decision_accuracy_tol_pct", "tolerance accuracy (%)", "fig2c_exp2_tolerance_accuracy.png")]:
        fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
        for ax, world in zip(axes, ("dropped", "unchanged")):
            lines(ax, df[df["world"] == world], "age_label", metric, f"Exp 2 ({world} world): stored history age", ylabel)
            ax.set_xlabel("age of newest stored observation")
        axes[0].legend(ncol=3, fontsize=8)
        save(fig, out_dir, fname)


def fig3(out_dir):
    df = load("exp3_noisy_observations", out_dir)
    fig, axes = plt.subplots(1, 3, figsize=(15, 3.8))
    grouped_bars(axes[0], df, "noise_level", "unnecessary_switches", "Exp 3: unnecessary switches (close-contest)", "switches per run")
    grouped_bars(axes[1], df, "noise_level", "poor_time_pct", "Exp 3: poor-connection time", "% of time")
    grouped_bars(axes[2], df, "noise_level", "decision_accuracy_tol_pct", "Exp 3: TOLERANCE accuracy (exact accuracy would punish staying)", "% of decisions")
    for ax in axes: ax.set_xlabel("noise level")
    axes[0].legend(ncol=3, fontsize=8)
    save(fig, out_dir, "fig3_exp3_noise.png")


def fig4(out_dir):
    df = load("exp4_incomplete_history", out_dir)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, world in zip(axes, ("dropped", "unchanged")):
        lines(ax, df[df["world"] == world], "n_obs", "poor_time_pct", f"Exp 4 ({world} world)", "poor-connection time (%)")
        ax.set_xlabel("stored observations per network")
    axes[0].legend(ncol=3, fontsize=8)
    save(fig, out_dir, "fig4_exp4_incomplete_history.png")


def heat(ax, mat, xlabels, ylabels, title, fmt="{:.0f}"):
    im = ax.imshow(mat, cmap="RdYlGn_r", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(len(xlabels))); ax.set_xticklabels(xlabels, fontsize=8)
    ax.set_yticks(range(len(ylabels))); ax.set_yticklabels(ylabels, fontsize=8)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat[i, j]
            ax.text(j, i, "N/A" if np.isnan(v) else fmt.format(v), ha="center", va="center", fontsize=7)
    ax.set_title(title, fontsize=9)
    return im


def fig5(out_dir):
    df = load("exp5_switching_cost", out_dir)
    d = df[df["alg"] == "D"]
    th = sorted(d["t_hold_s"].unique()); ti = sorted(d["t_int_s"].unique())
    mat = np.array([[d[(d.t_hold_s == a) & (d.t_int_s == b)]["poor_time_pct_mean"].mean() for b in ti] for a in th])
    fig, axes = plt.subplots(1, 3, figsize=(16, 3.9))
    im = heat(axes[0], mat, [f"{int(x)}" for x in ti], [f"{int(x)}" for x in th], "Exp 5: D poor-connection % (T_hold rows, T_int columns)")
    axes[0].set_xlabel("T_int (s)  [90 s = stress case]"); axes[0].set_ylabel("T_hold given to D (s)")
    fig.colorbar(im, ax=axes[0], fraction=0.04)
    c = df[df["alg"] == "C"].drop_duplicates("t_int_s").set_index("t_int_s").reindex(ti)
    hcol = {300.0: "#9467bd", 600.0: "#d62728", 1800.0: "#2ca02c", 3600.0: "#1f77b4"}
    axes[1].plot(range(len(ti)), c["poor_time_pct_mean"], marker="s", color="black", ls="--", label="C / B (no T_hold)")
    for a in th:
        s = d[d.t_hold_s == a].set_index("t_int_s").reindex(ti)
        axes[1].plot(range(len(ti)), s["poor_time_pct_mean"], marker="o", color=hcol[a], label=f"D, T_hold={int(a)}" + (" (default)" if a == 600 else " (session)" if a == 1800 else ""))
    axes[1].set_xticks(range(len(ti))); axes[1].set_xticklabels([f"{int(x)}" for x in ti]); axes[1].set_xlabel("T_int (s)")
    axes[1].set_ylabel("poor-connection time (%)"); axes[1].set_title("Exp 5: poor-connection time", fontsize=9); axes[1].legend(fontsize=7); axes[1].grid(alpha=0.3)
    for a in (600.0, 1800.0):
        s = d[d.t_hold_s == a].set_index("t_int_s").reindex(ti)
        axes[2].plot(range(len(ti)), s["interruption_total_s_mean"], marker="o", color=hcol[a], label=f"D, T_hold={int(a)}")
    axes[2].plot(range(len(ti)), c["interruption_total_s_mean"], marker="s", color="black", ls="--", label="C / B")
    axes[2].set_xticks(range(len(ti))); axes[2].set_xticklabels([f"{int(x)}" for x in ti]); axes[2].set_xlabel("T_int (s)")
    axes[2].set_ylabel("seconds offline per run"); axes[2].set_title("Exp 5: switching interruption", fontsize=9); axes[2].legend(fontsize=7); axes[2].grid(alpha=0.3)
    save(fig, out_dir, "fig5_exp5_switching_cost_grid.png")


def fig6(out_dir):
    df = load("exp6_changing_conditions", out_dir)
    tr = pd.read_csv(os.path.join(out_dir, "exp6_trace_seed0.csv"))
    fig, axes = plt.subplots(1, 3, figsize=(15, 3.8))
    grouped_bars(axes[0], df, "scenario", "recovery_time_s", "Exp 6: mean recovery time", "seconds")
    grouped_bars(axes[1], df, "scenario", "unnecessary_switches", "Exp 6: unnecessary switches", "per run")
    tr["alg"] = tr["algorithm"].str.split(":").str[0]
    for alg in algs_in(tr):
        s = tr[tr["alg"] == alg]
        axes[2].plot(s["t_s"], s["true_q_on"], label=alg, color=color(alg), lw=1.2)
    axes[2].axhline(0.5, color="k", ls=":", lw=0.8)
    axes[2].set_title("Exp 6 example run (seed 2026): true Q of connected network", fontsize=10)
    axes[2].set_xlabel("time (s); collapses at 600 s and 1200 s"); axes[2].set_ylabel("true Q")
    axes[2].legend(ncol=3, fontsize=7)
    for ax in axes: ax.grid(alpha=0.3)
    save(fig, out_dir, "fig6_exp6_changing_conditions.png")


def fig7(out_dir):
    df = load("exp7_sensitivity_tau_k", out_dir)
    ages = ["5min", "30min", "2h", "6h", "24h"]
    cols = sorted({(t, k) for t, k in zip(df.tau_minutes, df.k)})
    fig, axes = plt.subplots(2, 2, figsize=(14, 6.5))
    for r, geo in enumerate(("mild", "severe")):
        for c, world in enumerate(("dropped", "unchanged")):
            sub = df[(df.geometry == geo) & (df.world == world)]
            mat = np.array([[sub[(sub.age_label == a) & (sub.tau_minutes == t) & (sub.k == k)]["poor_time_pct_mean"].mean()
                             for (t, k) in cols] for a in ages])
            im = heat(axes[r, c], mat, [f"t{int(t)}\nk{k:g}" for t, k in cols], ages, f"Exp 7: D poor-connection % ({geo} geometry, {world} world)")
    axes[1, 0].set_xlabel("tau (min) / k  (t30,k0.2 = original default)"); axes[1, 1].set_xlabel("tau (min) / k")
    fig.colorbar(im, ax=axes, fraction=0.02)
    path = os.path.join(out_dir, "graphs", "fig7_exp7_tau_k_sensitivity.png")
    fig.savefig(path, dpi=150, bbox_inches="tight"); plt.close(fig); print("saved", path)


def fig8(out_dir):
    df = load("exp8_prior_sensitivity", out_dir)
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.2))
    algs = algs_in(df, ["C", "D", "D-fixed", "D-percand", "D-netmean"])
    grouped_bars(axes[0], df, "case", "poor_time_pct", "Exp 8: poor-connection time by prior definition (D = primary)", "% of time", algs)
    grouped_bars(axes[1], df, "case", "unnecessary_switches", "Exp 8: unnecessary switches", "per run", algs)
    axes[0].legend(ncol=3, fontsize=7)
    save(fig, out_dir, "fig8_exp8_prior_sensitivity.png")


def fig9(out_dir):
    df = load("exp9_logging_policy", out_dir)
    cases = list(dict.fromkeys(df["case"]))
    fig, axes = plt.subplots(2, len(cases), figsize=(4 * len(cases), 6.4))
    for j, case in enumerate(cases):
        sub = df[df["case"] == case]
        grouped_bars(axes[0, j], sub, "policy", "poor_time_pct", case, "poor-connection %" if j == 0 else "")
        grouped_bars(axes[1, j], sub, "policy", "unnecessary_switches", "", "unnecessary switches" if j == 0 else "")
    axes[0, 0].legend(fontsize=7)
    fig.suptitle("Exp 9: observation-logging policy (per_visit is the default; every_probe = original Batch 2)", fontsize=10)
    save(fig, out_dir, "fig9_exp9_logging_policy.png")


def fig10(out_dir):
    df = load("exp10_contradiction_reset", out_dir)
    fig, axes = plt.subplots(1, 3, figsize=(17, 4.2))
    algs = algs_in(df, ["C", "D", "D+P"])
    grouped_bars(axes[0], df, "case", "poor_time_pct", "Exp 10: poor-connection time (DR-x = extension, threshold x)", "% of time", algs)
    grouped_bars(axes[1], df, "case", "unnecessary_switches", "Exp 10: unnecessary switches", "per run", algs)
    dr = df[df["alg"].str.startswith("DR")]
    grouped_bars(axes[2], dr, "case", "reset_events", "Exp 10: history resets per run (D-R only)", "resets", algs_in(dr, []))
    axes[0].legend(ncol=2, fontsize=7)
    save(fig, out_dir, "fig10_exp10_contradiction_reset.png")


def main(out_dir=RESULTS_DIR):
    os.makedirs(os.path.join(out_dir, "graphs"), exist_ok=True)
    for f in (fig0_model, fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9, fig10):
        f(out_dir)


if __name__ == "__main__":
    main()
