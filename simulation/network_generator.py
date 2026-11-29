"""Scenario generator: builds simulated Wi-Fi environments.

All numbers are ILLUSTRATIVE simulation values - they are NOT NUST measurements.

A ``Scenario`` stores the ground-truth ``Network`` objects (evaluator only) and
can produce a ``ClientView`` containing only what a real client could observe.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import Dict, List, Optional

from algorithms.common import ClientView, Network

CAMPUS, LIBRARY, HOTSPOT = "campus", "library", "hotspot"

# Network id -> (display name, rssi dBm, throughput Mbps, latency ms, loss %)
ScenarioTable = Dict[str, tuple]


@dataclass(frozen=True)
class Scenario:
    """A named scenario: ground-truth networks plus the currently connected one."""

    scenario_id: int
    title: str
    description: str
    networks: List[Network]            # GROUND TRUTH - evaluator only
    current_network_id: Optional[str]

    def get_network(self, network_id: str) -> Network:
        for net in self.networks:
            if net.network_id == network_id:
                return net
        raise KeyError(f"Unknown network id: {network_id}")

    def client_view(self) -> ClientView:
        """Information a real client has: scan results + live probes of current network only."""
        scan = [n.to_scan_entry() for n in self.networks]
        live = None
        if self.current_network_id is not None:
            live = self.get_network(self.current_network_id).to_live_measurement()
        return ClientView(self.current_network_id, scan, live)


def _jitter(value: float, rel_std: float, rng: random.Random) -> float:
    """Multiply by (1 + N(0, rel_std)); no-op when rel_std == 0."""
    if rel_std <= 0:
        return value
    return value * max(0.0, 1.0 + rng.gauss(0.0, rel_std))


def _build(table: ScenarioTable, seed: int, jitter: float) -> List[Network]:
    """Create validated Network objects, optionally with seeded random jitter."""
    rng = random.Random(seed)
    networks = []
    for nid, (name, rssi, tp, lat, loss) in table.items():
        rssi_j = max(-119.0, min(-1.0, rssi + (rng.gauss(0.0, 2.0) * jitter if jitter > 0 else 0.0)))
        networks.append(Network(
            network_id=nid, name=name, rssi_dbm=round(rssi_j, 1),
            throughput_mbps=round(_jitter(tp, jitter, rng), 2),
            latency_ms=round(_jitter(lat, jitter, rng), 1),
            packet_loss_pct=round(min(100.0, _jitter(loss, jitter, rng)), 2)))
    return networks


def scenario_1(seed: int = 42, jitter: float = 0.0) -> Scenario:
    """Strongest signal is NOT the best network.

    Campus has the strongest RSSI but is congested; Library has weaker RSSI yet
    the best real performance. We start on the (poor) mobile hotspot.
    """
    table = {
        CAMPUS:  ("Campus Wi-Fi",   -55, 12.0, 90.0, 4.0),
        LIBRARY: ("Library Wi-Fi",  -62, 60.0, 20.0, 0.5),
        HOTSPOT: ("Mobile Hotspot", -72, 20.0, 50.0, 2.0),
    }
    return Scenario(1, "Strongest signal is not the best network",
                    "Campus has the strongest RSSI but is congested; Library performs best.",
                    _build(table, seed, jitter), HOTSPOT)


def scenario_2(seed: int = 42, jitter: float = 0.0) -> Scenario:
    """Current network deteriorates while another candidate becomes better.

    We are on Campus, whose QoS has collapsed. Library is both stronger and
    better-performing; the hotspot is a mediocre fallback.
    """
    table = {
        CAMPUS:  ("Campus Wi-Fi",   -60, 4.0, 150.0, 6.0),
        LIBRARY: ("Library Wi-Fi",  -52, 55.0, 25.0, 0.5),
        HOTSPOT: ("Mobile Hotspot", -70, 30.0, 45.0, 1.5),
    }
    return Scenario(2, "Current network deteriorates, another becomes better",
                    "Campus QoS has collapsed; Library is stronger and performs better.",
                    _build(table, seed, jitter), CAMPUS)


SCENARIOS = {1: scenario_1, 2: scenario_2}


def load_scenario(scenario_id: int, seed: int = 42, jitter: float = 0.0) -> Scenario:
    """Load a predefined scenario by id (1 or 2). jitter=0 gives the exact table values."""
    if scenario_id not in SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario_id}; choose from {sorted(SCENARIOS)}")
    if jitter < 0:
        raise ValueError("jitter must be >= 0")
    return SCENARIOS[scenario_id](seed=seed, jitter=jitter)
