
from real_world.scan_history import collect_scan_history


try:
    result = collect_scan_history(
        scan_count=5,
        interval_s=2.0,
    )

    print("\n" + "=" * 65)
    print("WI-FI SCAN RELIABILITY REPORT")
    print("=" * 65)

    for network_id, stats in result.reliability.items():

        print(f"\nNetwork: {network_id}")
        print(f"Median RSSI: {stats.median_rssi_dbm:.2f} dBm")
        print(f"RSSI MAD: {stats.rssi_mad_db:.2f} dB")
        print(f"Detection ratio: {stats.detection_ratio:.2f}")
        print(f"BSSID consistency: {stats.bssid_consistency}")
        print(
            f"Detected scans: "
            f"{stats.detected_scans}/{stats.expected_scans}"
        )
        print(
            f"Latest observation age: "
            f"{stats.latest_age_s:.2f} seconds"
        )
        print(f"Fresh: {stats.fresh}")
        print(
            f"Enough observations: "
            f"{stats.has_enough_observations}"
        )

except Exception as exc:
    print(f"\nCollection failed: {exc}")
