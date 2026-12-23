
"""Shared data model and decision format used by every algorithm."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Network:
    """A simulated Wi-Fi network (ground truth)."""

    network_id: str
    name: str
    rssi_dbm: float
    throughput_mbps: float
    latency_ms: float
    packet_loss_pct: float
    available: bool = True

    def __post_init__(self) -> None:
        if not self.network_id:
            raise ValueError("network_id must be a non-empty string")
        if not -120.0 <= self.rssi_dbm <= 0.0:
            raise ValueError("rssi_dbm must be in [-120, 0]")
        if self.throughput_mbps < 0:
            raise ValueError("throughput_mbps must be >= 0")
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be >= 0")
        if not 0.0 <= self.packet_loss_pct <= 100.0:
            raise ValueError("packet_loss_pct must be in [0, 100]")

    def to_scan_entry(self) -> "ScanEntry":
        return ScanEntry(
            self.network_id, self.name, self.rssi_dbm, self.available
        )

    def to_live_measurement(self) -> "LiveMeasurement":
        return LiveMeasurement(
            self.network_id,
            self.rssi_dbm,
            self.throughput_mbps,
            self.latency_ms,
            self.packet_loss_pct,
        )


@dataclass(frozen=True)
class ScanEntry:
    """One Wi-Fi network discovered during a scan."""

    network_id: str
    name: str
    rssi_dbm: float
    available: bool = True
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
    """Information available to a network-selection algorithm."""

    current_network_id: Optional[str]
    scan: List[ScanEntry]
    live: Optional[LiveMeasurement] = None

    # Per-network scan evidence scores, each between 0 and 1.
    # An absent entry means no scan evidence was supplied.
    scan_evidence: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (
            self.live is not None
            and self.live.network_id != self.current_network_id
        ):
            raise ValueError(
                "live measurement must belong to the current network"
            )

        for network_id, score in self.scan_evidence.items():
            if not network_id:
                raise ValueError("scan evidence network ID cannot be empty")
            if not 0.0 <= score <= 1.0:
                raise ValueError(
                    "scan evidence scores must be between 0 and 1"
                )

    def scan_entry(
        self, network_id: Optional[str]
    ) -> Optional[ScanEntry]:
        for entry in self.scan:
            if entry.network_id == network_id:
                return entry
        return None

    def available_entries(self) -> List[ScanEntry]:
        return [entry for entry in self.scan if entry.available]

    def current_is_usable(self) -> bool:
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
    values: Dict[str, Any] = field(default_factory=dict)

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
    """Strongest RSSI entry, with deterministic tie-breaking."""
    if not entries:
        return None

    return sorted(
        entries,
        key=lambda entry: (-entry.rssi_dbm, entry.network_id),
    )[0]
