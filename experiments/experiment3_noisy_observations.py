"""Experiment 3 - Noisy / inconsistent observations.

Close-contest scenario (all three networks Q 0.52-0.58, so any switch is unnecessary).
Noise level raises: live probe noise (5/15/30 %), RSSI noise (1.5/3/5 dB) and noise on the stored
history values (std 0.03/0.08/0.15). History: 5 observations per network, newest 10 min old.
"""
from __future__ import annotations

from experiments.common import RESULTS_DIR, rng_for, run_grid, save, summarise
from simulation.experiment_scenarios import close_contest_networks, make_history_seeds
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig

LEVELS = {"low": (0.05, 1.5, 0.03), "medium": (0.15, 3.0, 0.08), "high": (0.30, 5.0, 0.15)}
GROUP = ["noise_level"]


def build_config(cond, seed):
    live, rssi, hist = LEVELS[cond["noise_level"]]
    nets = close_contest_networks()
    seeds = make_history_seeds(nets, 5, 600.0, rng_for(seed), sigma=hist)
    return TimelineConfig(tuple(nets), CAMPUS, history_seeds=seeds, live_noise_rel=live,
                          rssi_noise_db=rssi, event_times_s=())


def run(n_runs: int = 100, out_dir: str = RESULTS_DIR):
    raw = run_grid([{"noise_level": k} for k in LEVELS], build_config, n_runs)
    save(raw, summarise(raw, GROUP), "exp3_noisy_observations", out_dir)
    return raw


if __name__ == "__main__":
    run()
