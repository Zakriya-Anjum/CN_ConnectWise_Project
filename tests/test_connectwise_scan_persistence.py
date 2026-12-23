
from algorithms.common import ClientView, ScanEntry, LiveMeasurement
from algorithms.connectwise import ConnectWiseParams
from algorithms.connectwise_scan import ConnectWiseScanAlgorithm
from algorithms.history import MeasurementHistory


def make_view(scan_evidence):
    scan = [
        ScanEntry("eduroam", "eduroam", -60),
        ScanEntry("library", "NUST Central Library", -70),
        ScanEntry("unknown", "Unknown Network", -40),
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


def make_algorithm():
    history = MeasurementHistory()

    history.add("library", 0, 0.8)
    history.add("unknown", 0, 0.95)

    params = ConnectWiseParams(persistence_cycles=3)

    return ConnectWiseScanAlgorithm(
        history=history,
        params=params,
    )


def test_d_scan_requires_three_consecutive_qualifying_cycles():
    algorithm = make_algorithm()
    view = make_view({"library": 1.0})

    first = algorithm.decide(view, now_s=0)
    second = algorithm.decide(view, now_s=30)
    third = algorithm.decide(view, now_s=60)

    print("FIRST:", first.reason, first.values)
    print("SECOND:", second.reason, second.values)
    print("THIRD:", third.reason, third.values)

    assert not first.switch_recommended
    assert first.selected_network == "eduroam"
    assert first.values["persistence_streak"] == 1

    assert not second.switch_recommended
    assert second.selected_network == "eduroam"
    assert second.values["persistence_streak"] == 2

    assert third.switch_recommended
    assert third.selected_network == "library"
    assert third.values["persistence_streak"] == 3


def test_d_scan_resets_streak_when_evidence_becomes_insufficient():
    algorithm = make_algorithm()

    first = algorithm.decide(
        make_view({"library": 1.0}),
        now_s=0,
    )

    second = algorithm.decide(
        make_view({"library": 0.1}),
        now_s=30,
    )

    third = algorithm.decide(
        make_view({"library": 1.0}),
        now_s=60,
    )

    assert not first.switch_recommended
    assert first.values["persistence_streak"] == 1

    assert not second.switch_recommended
    assert second.selected_network == "eduroam"

    assert not third.switch_recommended
    assert third.selected_network == "eduroam"
    assert third.values["persistence_streak"] == 1


def test_d_scan_restarts_streak_when_best_candidate_changes():
    algorithm = make_algorithm()

    first = algorithm.decide(
        make_view({"library": 1.0, "unknown": 0.0}),
        now_s=0,
    )

    second = algorithm.decide(
        make_view({"library": 0.0, "unknown": 1.0}),
        now_s=30,
    )

    third = algorithm.decide(
        make_view({"library": 0.0, "unknown": 1.0}),
        now_s=60,
    )

    assert not first.switch_recommended
    assert first.values["persistence_streak"] == 1

    assert not second.switch_recommended
    assert second.selected_network == "eduroam"
    assert second.values["persistence_streak"] == 1

    assert not third.switch_recommended
    assert third.selected_network == "eduroam"
    assert third.values["persistence_streak"] == 2
