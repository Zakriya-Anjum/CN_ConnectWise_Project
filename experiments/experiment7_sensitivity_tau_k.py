"""Experiment 7 - tau and k sensitivity on two stale-history geometries (Algorithm D only).

tau in {10, 30, 120, 360} min  x  k in {0.0, 0.1, 0.2}   (tau=30, k=0.2 is the ORIGINAL default).
Geometry 'mild' (current Q~0.41) and 'severe' (current Q~0.22); worlds 'dropped'/'unchanged';
history age 5 min, 30 min, 2 h, 6 h, 24 h. All settings are reported, including unfavourable ones.
Defaults of D are not changed by this experiment.
"""
from __future__ import annotations

from experiments.cases import build_case
from experiments.common import RESULTS_DIR, d_spec, run_grid, save, summarise

TAU = [10.0, 30.0, 120.0, 360.0]
K = [0.0, 0.1, 0.2]
AGES = ["5min", "30min", "2h", "6h", "24h"]
GROUP = ["geometry", "world", "age_label", "tau_minutes", "k"]


def run(n_runs: int = 50, out_dir: str = RESULTS_DIR):
    conds = [{"geometry": g, "world": w, "age_label": a, "tau_minutes": t, "k": k}
             for g in ("mild", "severe") for w in ("dropped", "unchanged") for a in AGES for t in TAU for k in K]
    raw = run_grid(conds, lambda c, s: build_case(f"stale:{c['geometry']}:{c['world']}:{c['age_label']}", s), n_runs,
                   specs_fn=lambda c: [d_spec("D", "D: ConnectWise", {"tau_minutes": c["tau_minutes"], "k": c["k"]})])
    save(raw, summarise(raw, GROUP), "exp7_sensitivity_tau_k", out_dir)
    return raw


if __name__ == "__main__":
    run()
