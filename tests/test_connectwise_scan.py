
import pytest

from algorithms.common import ClientView, ScanEntry, LiveMeasurement
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.connectwise_scan import ConnectWiseScanAlgorithm
from algorithms.history import MeasurementHistory


def make_view(scan_evidence):
    scan = [
        ScanEntry(
            network_id="eduroam",
            name="eduroam",
            rssi_dbm=-60,
        ),
        ScanEntry(
            network_id="library",
            name="NUST Central Library",
            rssi_dbm=-70,
        ),
        ScanEntry(
            network_id="unknown",
            name="Unknown Network",
            rssi_dbm=-40,
        ),
    ]

    live = LiveMeasurement(
        network_id="eduroam",
        rssi_dbm=-60,
        throughput_mbps=0,
        latency_ms=1000,
        packet_loss_pct=50,
    )

    return ClientView(
        current_network_id="eduroam",
        scan=scan,
        live=live,
        scan_evidence=scan_evidence,
    )


def test_candidate_with_good_scan_evidence_can_be_selected():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 1.0, "unknown": 0.1})

    decision = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_candidate_without_scan_evidence_is_excluded():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 0.0, "unknown": 0.0})

    decision = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    assert not decision.switch_recommended
    assert decision.selected_network == "eduroam"


def test_low_scan_evidence_is_excluded():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 0.2})

    decision = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    assert not decision.switch_recommended
    assert decision.selected_network == "eduroam"


def test_scan_evidence_adjusts_candidate_confidence():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 0.5})

    decision = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    candidate = next(
        row for row in decision.values["candidates"]
        if row["network_id"] == "library"
    )

    assert candidate["adjusted_confidence"] == pytest.approx(
        candidate["confidence"] * 0.5
    )


def test_perfect_scan_evidence_preserves_original_margin():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 1.0})

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    d_scan = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    original_candidate = next(
        row for row in original.values["candidates"]
        if row["network_id"] == "library"
    )

    scan_candidate = next(
        row for row in d_scan.values["candidates"]
        if row["network_id"] == "library"
    )

    assert scan_candidate["adjusted_margin"] == pytest.approx(
        original_candidate["margin"]
    )


def test_no_history_candidate_can_use_prior_with_good_scan_evidence():
    history = MeasurementHistory()

    view = make_view({"library": 1.0, "unknown": 1.0})

    decision = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    assert decision.switch_recommended
    assert decision.selected_network == "unknown"

    candidate = next(
        row for row in decision.values["candidates"]
        if row["network_id"] == "unknown"
    )

    assert candidate["num_observations"] == 0
    assert candidate["q_hat"] == 0.5
    assert candidate["scan_evidence_eligible"]


def test_disconnected_candidate_requires_scan_evidence():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 0.8, "unknown": 0.1})

    disconnected_view = ClientView(
        current_network_id=None,
        scan=view.scan,
        live=None,
        scan_evidence=view.scan_evidence,
    )

    decision = ConnectWiseScanAlgorithm(history).decide(
        disconnected_view, now_s=0
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_disconnected_without_sufficient_scan_evidence():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 0.1, "unknown": 0.1})

    disconnected_view = ClientView(
        current_network_id=None,
        scan=view.scan,
        live=None,
        scan_evidence=view.scan_evidence,
    )

    decision = ConnectWiseScanAlgorithm(history).decide(
        disconnected_view, now_s=0
    )

    assert not decision.switch_recommended


def test_original_algorithm_is_unchanged():
    history = MeasurementHistory()
    history.add("library", 0.8, 0)

    view = make_view({"library": 1.0})

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    d_scan = ConnectWiseScanAlgorithm(history).decide(view, now_s=0)

    assert original.algorithm != d_scan.algorithm
    assert original.values["q_current"] == d_scan.values["q_current"]


def test_invalid_minimum_scan_evidence_is_rejected():
    history = MeasurementHistory()

    with pytest.raises(ValueError):
        ConnectWiseScanAlgorithm(
            history,
            min_scan_evidence=1.5,
        )


def test_scan_evidence_out_of_range_is_rejected():
    with pytest.raises(ValueError):
        make_view({"library": 1.5})
