"""Named simulation cases shared by the sensitivity experiments (7-10).

case strings:
  stale:<geometry>:<world>:<age>   geometry mild|severe, world dropped|unchanged, age 5min|30min|2h|6h|24h
  noise:<level>                    low|medium|high (close-contest scenario)
  dynamic                          Campus then Library collapse (600 s, 1200 s)
  drift                            Campus degrades gradually (300-900 s)
  dip30 | dip90                    Campus collapses at 600 s and recovers after 30 / 90 s
Every case uses 5 stored seed observations per network (newest 5 min old unless the case says otherwise).
"""
from __future__ import annotations

from experiments.common import rng_for
from experiments.experiment2_stale_history import AGES_S
from experiments.experiment3_noisy_observations import LEVELS
from simulation.experiment_scenarios import (close_contest_networks, drift_networks, dip_networks,
                                             dynamic_networks, make_history_seeds, stale_networks)
from simulation.network_generator import CAMPUS
from simulation.timeline import TimelineConfig


def build_case(case: str, seed: int) -> TimelineConfig:
    parts = case.split(":")
    kind = parts[0]
    if kind == "stale":
        _, geometry, world, age = parts
        now_nets, observed = stale_networks(world, geometry)
        seeds = make_history_seeds(observed, 5, AGES_S[age], rng_for(seed))
        return TimelineConfig(tuple(now_nets), CAMPUS, history_seeds=seeds)
    if kind == "noise":
        live, rssi, hist = LEVELS[parts[1]]
        nets = close_contest_networks()
        seeds = make_history_seeds(nets, 5, 600.0, rng_for(seed), sigma=hist)
        return TimelineConfig(tuple(nets), CAMPUS, history_seeds=seeds, live_noise_rel=live,
                              rssi_noise_db=rssi, event_times_s=())
    if kind in ("dynamic", "drift", "dip30", "dip90"):
        if kind == "dynamic":
            nets, events = dynamic_networks()
            ev_times = (600.0, 1200.0)
        elif kind == "drift":
            nets, events = drift_networks()
            ev_times = (900.0,)
        else:
            nets, events = dip_networks(30.0 if kind == "dip30" else 90.0)
            ev_times = ()
        seeds = make_history_seeds(nets, 5, 300.0, rng_for(seed))
        return TimelineConfig(tuple(nets), CAMPUS, events=events, history_seeds=seeds, event_times_s=ev_times)
    raise ValueError(f"unknown case {case!r}")
