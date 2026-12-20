
import pytest

from algorithms.common import ClientView, LiveMeasurement, ScanEntry
from algorithms.connectwise_freshness import ConnectWiseFreshnessAlgorithm
from algorithms.history import MeasurementHistory


def make_view():
    return ClientView(
        current_network_id="eduroam",
        scan=[
            ScanEntry("eduroam", "eduroam", -60),
            ScanEntry("library", "Library", -65),
        ],
        live=LiveMeasurement(
            network_id="eduroam",
            rssi_dbm=-60,
            throughput_mbps=0,
            latency_ms=1000,
            packet_loss_pct=50,
        ),
    )


def test_fresh_history_can_be_selected():
    history = MeasurementHistory()

    for i in range(5):
        history.add("library", -300 - i * 30, 0.8, "test")

    decision = ConnectWiseFreshnessAlgorithm(history).decide(
        make_view(), now_s=0
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_stale_history_is_excluded():
    history = MeasurementHistory()

    for i in range(5):
        history.add("library", -7200 - i * 30, 0.8, "test")

    decision = ConnectWiseFreshnessAlgorithm(history).decide(
        make_view(), now_s=0
    )

    assert not decision.switch_recommended
    assert decision.selected_network == "eduroam"

    row = decision.values["candidates"][0]
    assert row["freshness_eligible"] is False


def test_missing_history_is_excluded():
    history = MeasurementHistory()

    decision = ConnectWiseFreshnessAlgorithm(history).decide(
        make_view(), now_s=0
    )

    assert not decision.switch_recommended
    assert decision.selected_network == "eduroam"

    row = decision.values["candidates"][0]
    assert row["freshness_eligible"] is False


def test_observation_at_freshness_boundary_is_accepted():
    history = MeasurementHistory()
    history.add("library", -1800, 0.8, "test")

    algorithm = ConnectWiseFreshnessAlgorithm(history)

    assert algorithm._is_fresh("library", 0)


def test_observation_just_outside_boundary_is_rejected():
    history = MeasurementHistory()
    history.add("library", -1801, 0.8, "test")

    algorithm = ConnectWiseFreshnessAlgorithm(history)

    assert not algorithm._is_fresh("library", 0)


def test_invalid_freshness_limit_is_rejected():
    with pytest.raises(ValueError):
        ConnectWiseFreshnessAlgorithm(
            MeasurementHistory(),
            max_age_s=0,
        )


def test_freshness_extension_uses_original_margin():
    history = MeasurementHistory()

    for i in range(5):
        history.add("library", -300 - i * 30, 0.8, "test")

    decision = ConnectWiseFreshnessAlgorithm(history).decide(
        make_view(), now_s=0
    )

    row = decision.values["candidates"][0]

    assert row["freshness_eligible"] is True
    assert row["margin"] == pytest.approx(0.05 + 0.2 * (1 - row["confidence"]) + 4 / 600)
