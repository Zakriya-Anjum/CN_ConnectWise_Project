
import pytest

from real_world.scan_reliability import (
    ScanObservation,
    summarize_network_scans,
)


def test_median_and_mad_ignore_single_rssi_spike():
    observations = [
        ScanObservation(1, "WiFi-A", -54, "AA"),
        ScanObservation(2, "WiFi-A", -56, "AA"),
        ScanObservation(3, "WiFi-A", -55, "AA"),
        ScanObservation(4, "WiFi-A", -72, "AA"),
        ScanObservation(5, "WiFi-A", -55, "AA"),
    ]

    result = summarize_network_scans(
        observations, "WiFi-A", 5, now_s=5
    )

    assert result is not None
    assert result.median_rssi_dbm == -55
    assert result.rssi_mad_db == 1
    assert result.detection_ratio == 1.0


def test_detection_ratio_accounts_for_missing_scans():
    observations = [
        ScanObservation(1, "WiFi-A", -55, "AA"),
        ScanObservation(3, "WiFi-A", -57, "AA"),
    ]

    result = summarize_network_scans(
        observations, "WiFi-A", 4, now_s=3
    )

    assert result is not None
    assert result.detected_scans == 2
    assert result.detection_ratio == 0.5


def test_bssid_consistency_detects_access_point_changes():
    observations = [
        ScanObservation(1, "WiFi-A", -55, "AA"),
        ScanObservation(2, "WiFi-A", -56, "AA"),
        ScanObservation(3, "WiFi-A", -54, "BB"),
        ScanObservation(4, "WiFi-A", -55, "AA"),
    ]

    result = summarize_network_scans(
        observations, "WiFi-A", 4, now_s=4
    )

    assert result is not None
    assert result.bssid_consistency == 0.75


def test_stale_observations_are_flagged():
    observations = [
        ScanObservation(10, "WiFi-A", -55, "AA"),
    ]

    result = summarize_network_scans(
        observations, "WiFi-A", 1, now_s=30, max_age_s=15
    )

    assert result is not None
    assert result.latest_age_s == 20
    assert result.fresh is False


def test_future_observations_are_ignored():
    observations = [
        ScanObservation(10, "WiFi-A", -55, "AA"),
        ScanObservation(20, "WiFi-A", -40, "AA"),
    ]

    result = summarize_network_scans(
        observations, "WiFi-A", 2, now_s=15
    )

    assert result is not None
    assert result.median_rssi_dbm == -55
    assert result.detected_scans == 1


def test_missing_network_returns_none():
    result = summarize_network_scans(
        [], "WiFi-A", 3, now_s=10
    )

    assert result is None


def test_invalid_expected_scan_count_is_rejected():
    with pytest.raises(ValueError):
        summarize_network_scans(
            [], "WiFi-A", 0, now_s=10
        )


def test_invalid_rssi_is_rejected():
    with pytest.raises(ValueError):
        ScanObservation(1, "WiFi-A", -130, "AA")
