"""Run ConnectWise with real Wi-Fi measurements and detailed network status."""

import time

from algorithms.common import ClientView, LiveMeasurement
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.history import MeasurementHistory
from real_world.monitor import collect_measurement
from real_world.windows_wifi import get_wifi_snapshot


DB_PATH = "data/real_world_history.db"


def main():
    # 1. Collect and save a fresh measurement of the connected network.
    measurement = collect_measurement(db_path=DB_PATH)

    # 2. Scan currently visible networks.
    current, networks = get_wifi_snapshot()

    if current is None:
        print("\nNo Wi-Fi connection detected.")
        return

    if current["ssid"] != measurement["network"]:
        print("\nConnection changed after measurement. Cannot make a reliable decision.")
        return

    # 3. Create the live measurement for the connected network.
    live = LiveMeasurement(
        network_id=measurement["network"],
        rssi_dbm=measurement["rssi_dbm"],
        throughput_mbps=measurement["download_mbps"],
        latency_ms=measurement["latency_ms"],
        packet_loss_pct=measurement["packet_loss_pct"],
    )

    # 4. Construct the information available to the algorithm.
    view = ClientView(
        current_network_id=current["ssid"],
        scan=networks,
        live=live,
    )

    now = time.time()
    available_ids = {entry.network_id for entry in networks}

    # 5. Load history and run Algorithm D.
    with MeasurementHistory(DB_PATH) as history:
        algorithm = ConnectWiseAlgorithm(history=history)
        decision = algorithm.decide(view, now_s=now)

        all_observations = history.observations()

        # Unique network IDs that have historical observations.
        historical_ids = {obs.network_id for obs in all_observations}

        visible_with_history = sorted(available_ids & historical_ids)
        visible_without_history = sorted(available_ids - historical_ids)
        unavailable_with_history = sorted(historical_ids - available_ids)

        print("\n========== NETWORK AVAILABILITY ==========")

        print("\nVISIBLE NETWORKS WITH HISTORY:")
        if visible_with_history:
            for network_id in visible_with_history:
                estimate = history.estimate(
                    network_id,
                    now,
                    algorithm.params.tau_s,
                    algorithm.params.n0,
                )
                print(
                    f"  {network_id}: "
                    f"samples={estimate.num_observations}, "
                    f"Q_hat={estimate.q_hat:.3f}, "
                    f"confidence={estimate.confidence:.3f}"
                )
        else:
            print("  None")

        print("\nVISIBLE NETWORKS WITHOUT HISTORY:")
        if visible_without_history:
            for network_id in visible_without_history:
                print(f"  {network_id}")
        else:
            print("  None")

        print("\nPREVIOUSLY MEASURED BUT CURRENTLY UNAVAILABLE:")
        if unavailable_with_history:
            for network_id in unavailable_with_history:
                estimate = history.estimate(
                    network_id,
                    now,
                    algorithm.params.tau_s,
                    algorithm.params.n0,
                )

                age = estimate.newest_age_s
                age_text = (
                    f"{age / 60:.1f} minutes ago"
                    if age is not None
                    else "unknown"
                )

                print(
                    f"  {network_id}: "
                    f"Q_hat={estimate.q_hat:.3f}, "
                    f"confidence={estimate.confidence:.3f}, "
                    f"latest observation={age_text}"
                )
        else:
            print("  None")

        print("\n========== CONNECTWISE RECOMMENDATION ==========")
        print(f"Current network:   {decision.current_network}")
        print(f"Recommended:       {decision.selected_network}")
        print(f"Switch suggested:  {decision.switch_recommended}")
        print(f"Reason:            {decision.reason}")

        print(
            "\nCurrent network QoS:",
            f"{decision.values['q_current']:.3f}"
            if "q_current" in decision.values
            else "Unknown",
        )

        candidates = decision.values.get("candidates", [])

        if candidates:
            print("\nCANDIDATE ANALYSIS:")
            for candidate in candidates:
                print(
                    f"  {candidate['network_id']}: "
                    f"Q_hat={candidate['q_hat']:.3f}, "
                    f"confidence={candidate['confidence']:.3f}, "
                    f"gain={candidate['gain']:+.3f}, "
                    f"margin={candidate['margin']:.3f}, "
                    f"passes={candidate['passes']}"
                )
        else:
            print("\nNo alternative candidate is currently available.")

        print("================================================")


if __name__ == "__main__":
    main()