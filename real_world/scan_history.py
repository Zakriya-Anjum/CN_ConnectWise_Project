
"""Collect repeated Wi-Fi observations for reliability analysis."""

from __future__ import annotations

import time
from dataclasses import dataclass

from real_world.windows_wifi import get_fresh_wifi_snapshot
from real_world.scan_reliability import (
    ScanObservation,
    ScanReliability,
    summarize_network_scans,
)


@dataclass(frozen=True)
class ScanHistoryResult:
    observations: list[ScanObservation]
    reliability: dict[str, ScanReliability]
    expected_scans: int


def collect_scan_history(
    scan_count: int = 5,
    interval_s: float = 2.0,
) -> ScanHistoryResult:
    """Collect repeated fresh scans and summarize network reliability."""

    if scan_count < 1:
        raise ValueError("scan_count must be at least 1")

    if interval_s < 0:
        raise ValueError("interval_s cannot be negative")

    observations: list[ScanObservation] = []

    for scan_number in range(scan_count):
        print(f"\nCollecting scan {scan_number + 1}/{scan_count}...")

        _, networks, _ = get_fresh_wifi_snapshot()

        timestamp = time.monotonic()

        for network in networks:
            observations.append(
                ScanObservation(
                    timestamp_s=timestamp,
                    network_id=network.network_id,
                    rssi_dbm=network.rssi_dbm,
                    bssid=network.bssid,
                )
            )

        print(f"Networks detected: {len(networks)}")

        if scan_number < scan_count - 1:
            time.sleep(interval_s)

    now = time.monotonic()

    network_ids = sorted({
        observation.network_id
        for observation in observations
    })

    reliability = {}

    for network_id in network_ids:
        result = summarize_network_scans(
            observations=observations,
            network_id=network_id,
            expected_scans=scan_count,
            now_s=now,
        )

        if result is not None:
            reliability[network_id] = result

    return ScanHistoryResult(
        observations=observations,
        reliability=reliability,
        expected_scans=scan_count,
    )
