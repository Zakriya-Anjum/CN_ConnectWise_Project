"""Shared data model and decision format used by every algorithm.

Information boundary (important for the research design)
--------------------------------------------------------
* ``Network``          - full simulated network INCLUDING ground-truth QoS values.
                         Only the scenario and the evaluator may hold these.
* ``ClientView``       - what a real laptop could know: a Wi-Fi scan (RSSI and
                         availability of each network) plus LIVE probe results
                         of the CURRENTLY CONNECTED network only.
Algorithms receive only a ``ClientView``, never a ``Network``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Network:
    """A simulated Wi-Fi network (ground truth). Validated on creation."""

    network_id: str
    name: str
    rssi_dbm: float        # received signal strength, e.g. -55 (closer to 0 is stronger)
    throughput_mbps: float
    latency_ms: float
    packet_loss_pct: float  # percent, 0-100
    available: bool = True

    def __post_init__(self) -> None:
        if not self.network_id:
            raise ValueError("network_id must be a non-empty string")
        if not -120.0 <= self.rssi_dbm <= 0.0:
            raise ValueError(f"rssi_dbm must be in [-120, 0], got {self.rssi_dbm}")
        if self.throughput_mbps < 0:
            raise ValueError("throughput_mbps must be >= 0")
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be >= 0")
        if not 0.0 <= self.packet_loss_pct <= 100.0:
            raise ValueError("packet_loss_pct must be in [0, 100]")

    def to_scan_entry(self) -> "ScanEntry":
        """What a Wi-Fi scan reveals about this network."""
        return ScanEntry(self.network_id, self.name, self.rssi_dbm, self.available)

    def to_live_measurement(self) -> "LiveMeasurement":
        """What live probes reveal. Only valid for the CONNECTED network."""
        return LiveMeasurement(self.network_id, self.rssi_dbm, self.throughput_mbps,
                               self.latency_ms, self.packet_loss_pct)


@dataclass(frozen=True)
class ScanEntry:
    """One Wi-Fi network discovered during a scan."""

    network_id: str
    name: str
    rssi_dbm: float
    available: bool = True

    # Additional information reported by the access point.
    bssid: Optional[str] = None
    signal_percent: Optional[int] = None
    band: Optional[str] = None
    channel: Optional[int] = None
    connected_stations: Optional[int] = None
    channel_utilization_pct: Optional[float] = None


@dataclass(frozen=True)
class LiveMeasurement:
    """Live probe results of the currently connected network."""

    network_id: str
    rssi_dbm: float
    throughput_mbps: float
    latency_ms: float
    packet_loss_pct: float


@dataclass(frozen=True)
class ClientView:
    """Everything a selection algorithm is allowed to see."""

    current_network_id: Optional[str]
    scan: List[ScanEntry]
    live: Optional[LiveMeasurement] = None  # None if not connected

    def __post_init__(self) -> None:
        if self.live is not None and self.live.network_id != self.current_network_id:
            raise ValueError("live measurement must belong to the current network")

    def scan_entry(self, network_id: Optional[str]) -> Optional[ScanEntry]:
        """Return the scan entry for an id, or None if it was not scanned."""
        for entry in self.scan:
            if entry.network_id == network_id:
                return entry
        return None

    def available_entries(self) -> List[ScanEntry]:
        return [e for e in self.scan if e.available]

    def current_is_usable(self) -> bool:
        """True if we are connected to a network that is still visible and available."""
        entry = self.scan_entry(self.current_network_id)
        return entry is not None and entry.available


@dataclass
class Decision:
    """Structured result returned by every algorithm."""

    algorithm: str
    current_network: Optional[str]
    selected_network: Optional[str]
    switch_recommended: bool
    reason: str
    values: Dict[str, Any] = field(default_factory=dict)  # algorithm-specific numbers

    def to_dict(self) -> Dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "current_network": self.current_network,
            "selected_network": self.selected_network,
            "switch_recommended": self.switch_recommended,
            "reason": self.reason,
            "values": dict(self.values),
        }


def strongest(entries: List[ScanEntry]) -> Optional[ScanEntry]:
    """Strongest RSSI entry; ties broken by network_id so results are deterministic."""
    if not entries:
        return None
    return sorted(entries, key=lambda e: (-e.rssi_dbm, e.network_id))[0]
