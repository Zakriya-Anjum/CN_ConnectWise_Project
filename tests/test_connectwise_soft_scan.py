
import pytest

from algorithms.common import ClientView, ScanEntry, LiveMeasurement
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.connectwise_soft_scan import ConnectWiseSoftScanAlgorithm
from algorithms.history import MeasurementHistory


def make_view(scan_evidence):
    scan = [
        ScanEntry("eduroam", "eduroam", -60),
        ScanEntry("library", "NUST Central Library", -70),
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


def test_good_scan_evidence_candidate_can_be_selected():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    decision = ConnectWiseSoftScanAlgorithm(history).decide(
        make_view({"library": 1.0}),
        now_s=0,
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_low_scan_evidence_does_not_hard_reject_strong_candidate():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    decision = ConnectWiseSoftScanAlgorithm(history).decide(
        make_view({"library": 0.0}),
        now_s=0,
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"

    candidate = decision.values["candidates"][0]

    assert candidate["scan_evidence"] == 0.0
    assert candidate["passes_soft_scan"]


def test_scan_evidence_adjusts_confidence():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    decision = ConnectWiseSoftScanAlgorithm(history).decide(
        make_view({"library": 0.5}),
        now_s=0,
    )

    candidate = decision.values["candidates"][0]

    assert candidate["adjusted_confidence"] == pytest.approx(
        candidate["confidence"] * 0.5
    )


def test_perfect_scan_evidence_preserves_original_margin():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    view = make_view({"library": 1.0})

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    soft = ConnectWiseSoftScanAlgorithm(history).decide(view, now_s=0)

    original_candidate = original.values["candidates"][0]
    soft_candidate = soft.values["candidates"][0]

    assert soft_candidate["adjusted_margin"] == pytest.approx(
        original_candidate["margin"]
    )


def test_disconnected_selection_does_not_require_scan_threshold():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    view = make_view({"library": 0.1})

    disconnected_view = ClientView(
        current_network_id=None,
        scan=view.scan,
        live=None,
        scan_evidence=view.scan_evidence,
    )

    decision = ConnectWiseSoftScanAlgorithm(history).decide(
        disconnected_view,
        now_s=0,
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_original_algorithm_is_unchanged():
    history = MeasurementHistory()
    history.add("library", 0, 0.8)

    view = make_view({"library": 0.5})

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    soft = ConnectWiseSoftScanAlgorithm(history).decide(view, now_s=0)

    assert original.algorithm != soft.algorithm
    assert original.values["q_current"] == soft.values["q_current"]
