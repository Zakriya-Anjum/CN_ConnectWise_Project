"""Experiment 5 - Switching-cost sensitivity grid (original equation P_sw = T_int / T_hold, UNCHANGED).

Grid: T_hold in {300, 600, 1800, 3600} s  x  T_int in {2, 10, 30, 90} s.
  * T_int is both the true outage per switch and the T_int given to D (oracle simplification, see README).
  * 90 s is kept as a STRESS condition (captive-portal / 802.1X-like outage), not a typical Wi-Fi re-association.
  * Modest-gain scenario: Campus Q~0.43 -> Library Q~0.56. History: 5 observations per network, newest 5 min old.

How T_hold is justified (written down as a rule, not chosen from results):
  The proposal default T_hold = 600 s is kept as D's default in every other experiment. In this experiment
  the simulated session lasts 1800 s and the user does not move, so the scenario-matched expected stay is
  T_hold = session length = 1800 s; it is only a labelled REFERENCE row. Full disclosure: the technical audit
  that preceded this change had already shown how T_hold affects D, so no T_hold is presented as tuned -
  all 16 cells are reported. Algorithms A, B and C do not use T_hold (their rows repeat across T_hold).
"""
from __future__ import annotations

import os

import pandas as pd

from experiments.common import RESULTS_DIR, algorithm_specs, rng_for, run_grid, save, summarise
from simulation.experiment_scenarios import make_history_seeds, modest_gain_networks, quality_of
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig

T_HOLD = [300.0, 600.0, 1800.0, 3600.0]
T_INT = [2.0, 10.0, 30.0, 90.0]
GROUP = ["t_hold_s", "t_int_s"]
SESSION_S = 1800.0      # reference T_hold = simulated session length


def build_config(cond, seed):
    nets = modest_gain_networks()
    seeds = make_history_seeds(nets, 5, 300.0, rng_for(seed))
    return TimelineConfig(tuple(nets), CAMPUS, history_seeds=seeds, interruption_s=cond["t_int_s"])


def analytic_breakeven() -> pd.DataFrame:
    """ANALYTIC (no simulation): from the scenario's true Q values. Break-even T_int: switching pays if
    gain*T_hold >= Q_c*T_int (outage at zero quality). D accepts T_int up to (gain - M0 - k(1-C))*T_hold at C=0.8."""
    nets = modest_gain_networks()
    q_s, q_c = quality_of(nets[0]), quality_of(nets[1])
    gain = q_c - q_s
    rows = [{"t_hold_s": th, "q_current": round(q_s, 3), "q_candidate": round(q_c, 3), "gain": round(gain, 3),
             "breakeven_t_int_s": round(gain * th / q_c, 1),
             "max_t_int_D_accepts_at_C0.8_s": round((gain - 0.05 - 0.2 * (1 - 0.8)) * th, 1)} for th in T_HOLD]
    return pd.DataFrame(rows)


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    conds = [{"t_hold_s": th, "t_int_s": ti} for th in T_HOLD for ti in T_INT]
    raw = run_grid(conds, build_config, n_runs,
                   specs_fn=lambda c: algorithm_specs(d_kw={"t_hold_s": c["t_hold_s"]}))
    save(raw, summarise(raw, GROUP), "exp5_switching_cost", out_dir)
    analytic_breakeven().to_csv(os.path.join(out_dir, "exp5_analytic_breakeven.csv"), index=False)
    return raw


if __name__ == "__main__":
    run()
