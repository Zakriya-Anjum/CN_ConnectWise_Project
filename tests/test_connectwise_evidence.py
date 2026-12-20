
import pytest

from algorithms.common import ClientView, LiveMeasurement, ScanEntry
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.connectwise_evidence import ConnectWiseEvidenceAlgorithm
from algorithms.history import MeasurementHistory


def make_view():
    """Create a connected network with two available alternatives."""
    return ClientView(
        current_network_id="eduroam",
        scan=[
            ScanEntry("eduroam", "eduroam", -60),
            ScanEntry("library", "Library", -70),
            ScanEntry("unknown", "Unknown", -40),
        ],
        live=LiveMeasurement(
            network_id="eduroam",
            rssi_dbm=-60,
            throughput_mbps=0,
            latency_ms=1000,
            packet_loss_pct=50,
        ),
    )


def add_history(history, network_id, quality=0.8, count=5):
    for i in range(count):
        history.add(
            network_id=network_id,
            timestamp_s=-(60 + i * 30),
            quality=quality,
            source="test",
        )


def test_unobserved_candidate_is_excluded():
    history = MeasurementHistory()
    add_history(history, "library")

    view = make_view()

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    extended = ConnectWiseEvidenceAlgorithm(history).decide(view, now_s=0)

    original_unknown = next(
        row for row in original.values["candidates"]
        if row["network_id"] == "unknown"
    )

    assert original_unknown["passes"] is True

    assert extended.switch_recommended
    assert extended.selected_network == "library"

    unknown = next(
        row for row in extended.values["candidates"]
        if row["network_id"] == "unknown"
    )

    assert unknown["evidence_eligible"] is False


def test_no_historical_evidence_means_no_switch():
    history = MeasurementHistory()

    decision = ConnectWiseEvidenceAlgorithm(history).decide(
        make_view(), now_s=0
    )

    assert not decision.switch_recommended
    assert decision.selected_network == "eduroam"
    assert decision.values["evidence_requirement"] == 1


def test_candidate_with_history_can_be_selected():
    history = MeasurementHistory()
    add_history(history, "library", quality=0.8)

    decision = ConnectWiseEvidenceAlgorithm(history).decide(
        make_view(), now_s=0
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_unobserved_candidates_are_not_joined_when_disconnected():
    history = MeasurementHistory()
    add_history(history, "library", quality=0.8)

    view = ClientView(
        current_network_id=None,
        scan=[
            ScanEntry("unknown", "Unknown", -40),
            ScanEntry("library", "Library", -70),
        ],
    )

    decision = ConnectWiseEvidenceAlgorithm(history).decide(
        view, now_s=0
    )

    assert decision.switch_recommended
    assert decision.selected_network == "library"


def test_no_history_when_disconnected_returns_no_candidate():
    history = MeasurementHistory()

    view = ClientView(
        current_network_id=None,
        scan=[
            ScanEntry("unknown", "Unknown", -40),
        ],
    )

    decision = ConnectWiseEvidenceAlgorithm(history).decide(
        view, now_s=0
    )

    assert not decision.switch_recommended
    assert decision.selected_network is None


def test_original_algorithm_is_not_modified():
    history = MeasurementHistory()
    add_history(history, "library", quality=0.8)

    view = make_view()

    original = ConnectWiseAlgorithm(history).decide(view, now_s=0)
    extended = ConnectWiseEvidenceAlgorithm(history).decide(view, now_s=0)

    assert original.algorithm == "D: ConnectWise"
    assert extended.algorithm == "D+Evidence"
