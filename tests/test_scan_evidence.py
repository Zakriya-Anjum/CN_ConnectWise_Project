
import math
import pytest

from algorithms.scan_evidence import calculate_scan_evidence
from real_world.scan_reliability import ScanReliability


def make_reliability(
    detected_scans=5,
    expected_scans=5,
    mad=0.0,
    age=0.0,
):
    return ScanReliability(
        network_id="wifi_test",
        median_rssi_dbm=-55.0,
        rssi_mad_db=mad,
        detection_ratio=detected_scans / expected_scans,
        bssid_consistency=1.0,
        detected_scans=detected_scans,
        expected_scans=expected_scans,
        latest_age_s=age,
        fresh=age <= 15.0,
    )


def test_perfect_scan_evidence():
    result = calculate_scan_evidence(make_reliability())

    assert result.score == pytest.approx(1.0)
    assert result.enough_observations is True


def test_intermittent_detection_reduces_score():
    result = calculate_scan_evidence(
        make_reliability(detected_scans=3, expected_scans=5)
    )

    assert result.detection_factor == pytest.approx(0.6)
    assert result.score < 1.0


def test_high_rssi_variation_reduces_score():
    result = calculate_scan_evidence(
        make_reliability(mad=6.0)
    )

    assert result.stability_factor == pytest.approx(math.exp(-1))
    assert result.score < 1.0


def test_stale_observation_reduces_score():
    result = calculate_scan_evidence(
        make_reliability(age=15.0)
    )

    assert result.freshness_factor == pytest.approx(math.exp(-1))
    assert result.score < 1.0


def test_insufficient_samples_reduce_score():
    result = calculate_scan_evidence(
        make_reliability(detected_scans=1, expected_scans=5)
    )

    assert result.enough_observations is False
    assert result.sample_factor == pytest.approx(1 / 3)


def test_three_observations_are_sufficient():
    result = calculate_scan_evidence(
        make_reliability(detected_scans=3, expected_scans=5)
    )

    assert result.enough_observations is True
    assert result.sample_factor == pytest.approx(1.0)


def test_score_is_between_zero_and_one():
    result = calculate_scan_evidence(
        make_reliability(
            detected_scans=4,
            expected_scans=5,
            mad=3.0,
            age=10.0,
        )
    )

    assert 0.0 <= result.score <= 1.0


def test_invalid_max_age_is_rejected():
    with pytest.raises(ValueError):
        calculate_scan_evidence(
            make_reliability(),
            max_age_s=0,
        )


def test_invalid_mad_scale_is_rejected():
    with pytest.raises(ValueError):
        calculate_scan_evidence(
            make_reliability(),
            mad_scale_db=0,
        )


def test_invalid_min_observations_is_rejected():
    with pytest.raises(ValueError):
        calculate_scan_evidence(
            make_reliability(),
            min_observations=0,
        )
