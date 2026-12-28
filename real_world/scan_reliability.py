
"""Reliability analysis for repeated Wi-Fi scan observations."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class ScanObservation:
    timestamp_s: float
    network_id: str
    rssi_dbm: float
    bssid: Optional[str] = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.timestamp_s):
            raise ValueError("timestamp_s must be finite")

        if not self.network_id:
            raise ValueError("network_id must not be empty")

        if not math.isfinite(self.rssi_dbm):
            raise ValueError("rssi_dbm must be finite")

        if not -120.0 <= self.rssi_dbm <= 0.0:
            raise ValueError("rssi_dbm must be between -120 and 0")


@dataclass(frozen=True)
class ScanReliability:
    network_id: str
    median_rssi_dbm: float
    rssi_mad_db: float
    detection_ratio: float
    bssid_consistency: Optional[float]
    detected_scans: int
    expected_scans: int
    latest_age_s: float
    fresh: bool

    @property
    def has_enough_observations(self) -> bool:
        """Whether enough samples exist to evaluate RSSI stability."""
        return self.detected_scans >= 3


def summarize_network_scans(
    observations: Iterable[ScanObservation],
    network_id: str,
    expected_scans: int,
    now_s: float,
    max_age_s: float = 15.0,
) -> Optional[ScanReliability]:

    if not network_id:
        raise ValueError("network_id must not be empty")

    if expected_scans < 1:
        raise ValueError("expected_scans must be >= 1")

    if not math.isfinite(now_s):
        raise ValueError("now_s must be finite")

    if not math.isfinite(max_age_s) or max_age_s < 0:
        raise ValueError("max_age_s must be finite and >= 0")

    selected = [
        obs for obs in observations
        if obs.network_id == network_id and obs.timestamp_s <= now_s
    ]

    if not selected:
        return None

    # Keep one strongest observation per scan timestamp.
    by_scan: dict[float, ScanObservation] = {}

    for obs in selected:
        previous = by_scan.get(obs.timestamp_s)

        if previous is None or obs.rssi_dbm > previous.rssi_dbm:
            by_scan[obs.timestamp_s] = obs

    scan_observations = list(by_scan.values())

    rssi_values = [
        obs.rssi_dbm for obs in scan_observations
    ]

    median_rssi = float(statistics.median(rssi_values))

    mad = float(
        statistics.median(
            abs(value - median_rssi)
            for value in rssi_values
        )
    )

    detected_scans = len(scan_observations)

    detection_ratio = min(
        1.0,
        detected_scans / expected_scans
    )

    bssid_counts: dict[str, int] = {}

    for obs in selected:
        if obs.bssid:
            normalized = obs.bssid.strip().lower()

            if normalized:
                bssid_counts[normalized] = (
                    bssid_counts.get(normalized, 0) + 1
                )

    bssid_consistency = None

    if bssid_counts:
        bssid_consistency = (
            max(bssid_counts.values()) / sum(bssid_counts.values())
        )

    latest_timestamp = max(
        obs.timestamp_s for obs in selected
    )

    latest_age = max(
        0.0,
        now_s - latest_timestamp
    )

    return ScanReliability(
        network_id=network_id,
        median_rssi_dbm=median_rssi,
        rssi_mad_db=mad,
        detection_ratio=detection_ratio,
        bssid_consistency=bssid_consistency,
        detected_scans=detected_scans,
        expected_scans=expected_scans,
        latest_age_s=latest_age,
        fresh=latest_age <= max_age_s,
    )
