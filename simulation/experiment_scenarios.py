"""Illustrative network setups used by the experiments (NOT real measurements).

Networks keep the Batch 1 ids (campus, library, hotspot). Q values quoted in
comments use the default QosConfig and are rounded.
"""
from __future__ import annotations

import random
from typing import Dict, List, Sequence, Tuple

from algorithms.common import Network
from algorithms.qos_baseline import QosConfig, compute_qos_score
from simulation.network_generator import CAMPUS, HOTSPOT, LIBRARY
from simulation.timeline import ChangeEvent, HistorySeed


def _net(nid: str, name: str, rssi: float, tp: float, lat: float, loss: float) -> Network:
    return Network(nid, name, rssi, tp, lat, loss)


def quality_of(net: Network, qos: QosConfig = QosConfig()) -> float:
    return compute_qos_score(net.throughput_mbps, net.packet_loss_pct, net.latency_ms, net.rssi_dbm, qos)


def stale_networks(world: str, geometry: str = "mild") -> Tuple[List[Network], List[Network]]:
    """(networks as they are NOW, networks as they were when OBSERVED).

    Library has the strongest RSSI and was observed in a good state (Q~0.76). world='dropped': library has
    since collapsed (Q~0.32); world='unchanged': library is still good. Hotspot is steady (Q~0.56) in both.
    Two geometries differ in how bad the CURRENT network (campus) is:
      'mild'   (default, Experiment 2): campus Q~0.41, so prior - Q_s ~ 0.14
      'severe' : campus Q~0.22 (RSSI -75), so prior - Q_s ~ 0.33
    (D can switch on zero-confidence candidates only if prior - Q_s >= M0 + k + P_sw ~ 0.26.)
    """
    if geometry not in ("mild", "severe"):
        raise ValueError("geometry must be 'mild' or 'severe'")
    campus = (_net(CAMPUS, "Campus Wi-Fi", -62, 10.0, 90.0, 3.0) if geometry == "mild"
              else _net(CAMPUS, "Campus Wi-Fi", -75, 4.0, 140.0, 6.0))
    hotspot = _net(HOTSPOT, "Mobile Hotspot", -70, 35.0, 45.0, 1.5)
    lib_good = _net(LIBRARY, "Library Wi-Fi", -50, 60.0, 20.0, 0.5)
    lib_now = _net(LIBRARY, "Library Wi-Fi", -50, 8.0, 140.0, 6.0) if world == "dropped" else lib_good
    if world not in ("dropped", "unchanged"):
        raise ValueError("world must be 'dropped' or 'unchanged'")
    return [campus, lib_now, hotspot], [campus, lib_good, hotspot]


def close_contest_networks() -> List[Network]:
    """Three networks with nearly equal quality (Q 0.52-0.58): any switch is unnecessary."""
    return [_net(CAMPUS, "Campus Wi-Fi", -60, 28.0, 55.0, 2.0),
            _net(LIBRARY, "Library Wi-Fi", -58, 35.0, 50.0, 2.0),
            _net(HOTSPOT, "Mobile Hotspot", -63, 30.0, 60.0, 2.5)]


def modest_gain_networks() -> List[Network]:
    """Current campus is poor (Q~0.43); library is somewhat better (Q~0.56) - a modest gain."""
    return [_net(CAMPUS, "Campus Wi-Fi", -62, 12.0, 80.0, 3.0),
            _net(LIBRARY, "Library Wi-Fi", -52, 30.0, 55.0, 2.5),
            _net(HOTSPOT, "Mobile Hotspot", -72, 15.0, 70.0, 3.0)]


def dynamic_networks() -> Tuple[List[Network], Tuple[ChangeEvent, ...]]:
    """Start on a good campus (Q~0.65). At 600 s campus collapses; at 1200 s library collapses."""
    nets = [_net(CAMPUS, "Campus Wi-Fi", -58, 45.0, 35.0, 1.0),
            _net(LIBRARY, "Library Wi-Fi", -55, 35.0, 45.0, 2.0),
            _net(HOTSPOT, "Mobile Hotspot", -68, 30.0, 50.0, 2.0)]
    events = (ChangeEvent(600.0, CAMPUS, {"throughput_mbps": 5.0, "latency_ms": 140.0, "packet_loss_pct": 6.0}),
              ChangeEvent(1200.0, LIBRARY, {"throughput_mbps": 6.0, "latency_ms": 120.0, "packet_loss_pct": 5.0}))
    return nets, events


def make_history_seeds(observed: Sequence[Network], n_obs: int, base_age_s: float, rng: random.Random,
                       sigma: float = 0.03, spacing_s: float = 60.0,
                       qos: QosConfig = QosConfig()) -> Tuple[HistorySeed, ...]:
    """n_obs stored observations per network; the newest is base_age_s old, others spacing_s older.

    Stored Q = Q of the network as observed + Gaussian noise (std sigma), clipped to [0, 1].
    """
    seeds = []
    for net in observed:
        q = quality_of(net, qos)
        for j in range(n_obs):
            seeds.append(HistorySeed(net.network_id, base_age_s + j * spacing_s,
                                     max(0.0, min(1.0, q + rng.gauss(0.0, sigma)))))
    return tuple(seeds)


_CAMPUS_GOOD = {"throughput_mbps": 45.0, "latency_ms": 35.0, "packet_loss_pct": 1.0}
_CAMPUS_BAD = {"throughput_mbps": 5.0, "latency_ms": 140.0, "packet_loss_pct": 6.0}


def drift_networks() -> Tuple[List[Network], Tuple[ChangeEvent, ...]]:
    """Gradual drift: Campus degrades linearly from good (Q~0.65) to bad (Q~0.29) between 300 s and 900 s
    (ten 60 s steps). Library (Q~0.59) and Hotspot (Q~0.53) stay steady."""
    nets, _ = dynamic_networks()
    events = []
    for j in range(1, 11):
        f = j / 10.0
        events.append(ChangeEvent(300.0 + 60.0 * j, CAMPUS,
                                  {k: _CAMPUS_GOOD[k] + (_CAMPUS_BAD[k] - _CAMPUS_GOOD[k]) * f for k in _CAMPUS_GOOD}))
    return nets, tuple(events)


def dip_networks(dip_s: float) -> Tuple[List[Network], Tuple[ChangeEvent, ...]]:
    """Temporary dip: Campus (good, Q~0.65) collapses at 600 s and RECOVERS after dip_s seconds."""
    nets, _ = dynamic_networks()
    return nets, (ChangeEvent(600.0, CAMPUS, dict(_CAMPUS_BAD)), ChangeEvent(600.0 + dip_s, CAMPUS, dict(_CAMPUS_GOOD)))
