
"""Scan evidence scoring for confidence-aware Wi-Fi selection.

This module evaluates scan evidence independently of QoS history.
It does not estimate throughput, latency, or packet loss.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from real_world.scan_reliability import ScanReliability


@dataclass(frozen=True)
class ScanEvidence:
    network_id: str
    score: float
    detection_factor: float
    stability_factor: float
    freshness_factor: float
    sample_factor: float
    enough_observations: bool


def calculate_scan_evidence(
    reliability: ScanReliability,
    max_age_s: float = 15.0,
    mad_scale_db: float = 6.0,
    min_observations: int = 3,
) -> ScanEvidence:
    """Calculate a 0-to-1 score representing the quality of scan evidence."""

    if max_age_s <= 0 or not math.isfinite(max_age_s):
        raise ValueError("max_age_s must be finite and > 0")

    if mad_scale_db <= 0 or not math.isfinite(mad_scale_db):
        raise ValueError("mad_scale_db must be finite and > 0")

    if min_observations < 1:
        raise ValueError("min_observations must be >= 1")

    if not math.isfinite(reliability.rssi_mad_db):
        raise ValueError("RSSI MAD must be finite")

    if reliability.rssi_mad_db < 0:
        raise ValueError("RSSI MAD cannot be negative")

    if not math.isfinite(reliability.detection_ratio):
        raise ValueError("Detection ratio must be finite")

    if not 0.0 <= reliability.detection_ratio <= 1.0:
        raise ValueError("Detection ratio must be between 0 and 1")

    if not math.isfinite(reliability.latest_age_s):
        raise ValueError("Latest observation age must be finite")

    if reliability.latest_age_s < 0:
        raise ValueError("Latest observation age cannot be negative")

    if reliability.detected_scans < 1:
        raise ValueError("At least one detected scan is required")

    # How consistently the network appeared in the expected scans.
    detection_factor = reliability.detection_ratio

    # Higher RSSI variation produces weaker evidence.
    stability_factor = math.exp(
        -reliability.rssi_mad_db / mad_scale_db
    )

    # Older observations progressively contribute less evidence.
    freshness_factor = math.exp(
        -reliability.latest_age_s / max_age_s
    )

    # A small number of observations cannot establish stability.
    sample_factor = min(
        1.0,
        reliability.detected_scans / min_observations
    )

    score = (
        detection_factor
        * stability_factor
        * freshness_factor
        * sample_factor
    )

    enough_observations = (
        reliability.detected_scans >= min_observations
    )

    return ScanEvidence(
        network_id=reliability.network_id,
        score=max(0.0, min(1.0, score)),
        detection_factor=detection_factor,
        stability_factor=stability_factor,
        freshness_factor=freshness_factor,
        sample_factor=sample_factor,
        enough_observations=enough_observations,
    )
