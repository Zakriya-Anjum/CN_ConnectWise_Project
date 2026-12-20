
"""Connect real Windows Wi-Fi measurements to three ConnectWise algorithms."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from algorithms.common import ClientView, LiveMeasurement
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.connectwise_evidence import ConnectWiseEvidenceAlgorithm
from algorithms.connectwise_freshness import ConnectWiseFreshnessAlgorithm
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import compute_qos_score

from real_world.windows_wifi import get_wifi_snapshot
from real_world.live_measurements import measure_live_network


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "data" / "real_world_history.sqlite"


def collect_live_measurement(
    current: Optional[dict],
) -> tuple[Optional[LiveMeasurement], Optional[float], Optional[dict]]:
    """Measure the connected network and calculate its QoS score."""

    if current is None:
        print("\nNo connected Wi-Fi network detected.")
        return None, None, None

    ssid = current["ssid"]
    rssi = current.get("rssi_dbm")

    if rssi is None:
        print("\nCould not obtain the current network's direct RSSI.")
        return None, None, None

    print(f"\nMeasuring connected network: {ssid}")
    print("Please wait while latency and throughput are measured...")

    measurements = measure_live_network()

    required = (
        "latency_ms",
        "packet_loss_pct",
        "download_mbps",
        "upload_mbps",
    )

    missing = [
        key for key in required
        if measurements.get(key) is None
        or (
            key in ("download_mbps", "upload_mbps")
            and measurements.get(key) <= 0
        )
    ]

    if measurements.get("error") or missing:
        print("\nLive measurement was incomplete.")

        if measurements.get("error"):
            print("Measurement error:", measurements["error"])

        if missing:
            print("Missing or invalid measurements:", ", ".join(missing))

        return None, None, measurements

    live = LiveMeasurement(
        network_id=ssid,
        rssi_dbm=float(rssi),
        throughput_mbps=float(measurements["download_mbps"]),
        latency_ms=float(measurements["latency_ms"]),
        packet_loss_pct=float(measurements["packet_loss_pct"]),
    )

    quality = compute_qos_score(
        throughput_mbps=live.throughput_mbps,
        loss_pct=live.packet_loss_pct,
        latency_ms=live.latency_ms,
        rssi_dbm=live.rssi_dbm,
    )

    return live, quality, measurements


def display_decision(title: str, decision) -> None:
    """Display an algorithm's recommendation and candidate analysis."""

    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

    print("Current network:", decision.current_network)
    print("Recommended network:", decision.selected_network)
    print("Switch recommended:", decision.switch_recommended)
    print("Reason:", decision.reason)

    candidates = decision.values.get("candidates", [])

    if not candidates:
        return

    print("\nCANDIDATE ANALYSIS")

    for candidate in candidates:
        print(f"\nNetwork: {candidate['network_id']}")
        print(f"Estimated quality: {candidate['q_hat']:.3f}")
        print(f"Confidence: {candidate['confidence']:.3f}")
        print(f"Historical observations: {candidate['num_observations']}")
        print(f"Estimated gain: {candidate['gain']:+.3f}")
        print(f"Required margin: {candidate['margin']:.3f}")
        print(f"Passes switching rule: {candidate['passes']}")

        if "evidence_eligible" in candidate:
            print(
                "Evidence eligible:",
                candidate["evidence_eligible"],
            )

        if "freshness_eligible" in candidate:
            age = candidate["newest_observation_age_s"]

            age_minutes = (
                age / 60 if age is not None else None
            )

            print("Freshness eligible:", candidate["freshness_eligible"])

            if age_minutes is not None:
                print(f"Newest observation age: {age_minutes:.1f} minutes")
            else:
                print("Newest observation age: unavailable")


def run_recommendation() -> None:
    """Collect real Wi-Fi data and compare three algorithms."""

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    history = MeasurementHistory(str(DATABASE_PATH))

    try:
        print("=" * 60)
        print("CONNECTWISE - REAL-WORLD ALGORITHM COMPARISON")
        print("=" * 60)

        # 1. Discover connected and nearby Wi-Fi networks.
        current, networks = get_wifi_snapshot()

        print("\nCURRENT CONNECTION")

        if current:
            print("SSID:", current["ssid"])
            print("BSSID:", current["bssid"])
            print("RSSI:", current["rssi_dbm"], "dBm")
        else:
            print("No connected Wi-Fi network.")

        print("\nAVAILABLE NETWORKS")

        if not networks:
            print("No nearby Wi-Fi networks detected.")

        for network in networks:
            print(
                f"- {network.name}: "
                f"RSSI {network.rssi_dbm:.1f} dBm, "
                f"signal {network.signal_percent}%, "
                f"channel {network.channel}, "
                f"utilization {network.channel_utilization_pct}"
            )

        # 2. Measure the currently connected network.
        live, quality, measurements = collect_live_measurement(current)

        now_s = time.time()

        # 3. Save a valid real observation.
        if current and live is not None and quality is not None:
            history.add(
                network_id=current["ssid"],
                timestamp_s=now_s,
                quality=quality,
                source="real_live",
            )

            print("\nCURRENT NETWORK MEASUREMENTS")
            print("Latency:", live.latency_ms, "ms")
            print("Packet loss:", live.packet_loss_pct, "%")
            print("Download:", live.throughput_mbps, "Mbps")
            print("Upload:", measurements["upload_mbps"], "Mbps")
            print(f"Current QoS score: {quality:.3f}")
            print("Real observation saved to SQLite.")

        # 4. Build the same ClientView for all algorithms.
        view = ClientView(
            current_network_id=current["ssid"] if current else None,
            scan=networks,
            live=live,
        )

        # 5. Run all three algorithms with identical input and history.
        algorithm_d = ConnectWiseAlgorithm(history=history)

        algorithm_evidence = ConnectWiseEvidenceAlgorithm(
            history=history
        )

        algorithm_freshness = ConnectWiseFreshnessAlgorithm(
            history=history,
            max_age_s=1800.0,
        )

        decision_d = algorithm_d.decide(view, now_s=now_s)
        decision_evidence = algorithm_evidence.decide(view, now_s=now_s)
        decision_freshness = algorithm_freshness.decide(view, now_s=now_s)

        # 6. Display results.
        display_decision("ORIGINAL ALGORITHM D", decision_d)

        display_decision("D+EVIDENCE", decision_evidence)

        display_decision(
            "D+EVIDENCE+FRESHNESS (30-MINUTE LIMIT)",
            decision_freshness,
        )

        print("\n" + "=" * 60)
        print("COMPARISON SUMMARY")
        print("=" * 60)

        decisions = [
            ("Algorithm D", decision_d),
            ("D+Evidence", decision_evidence),
            ("D+Evidence+Freshness", decision_freshness),
        ]

        for name, decision in decisions:
            print(
                f"{name}: "
                f"Selected={decision.selected_network}, "
                f"Switch={decision.switch_recommended}"
            )

        print("\nHistory database:", DATABASE_PATH)
        print("Automatic Wi-Fi switching: DISABLED")
        print("\nRecommendation comparison completed.")

    finally:
        history.close()


if __name__ == "__main__":
    run_recommendation()
