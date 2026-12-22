from real_world.windows_wifi import get_fresh_wifi_snapshot

try:
    current, networks, duration = get_fresh_wifi_snapshot()

    print(f"Scan completed in {duration:.2f} seconds")

    if current:
        print("\nConnected network:")
        print(current)

    print(f"\nDiscovered networks: {len(networks)}")

    for network in networks:
        print(
            f"{network.network_id} | "
            f"RSSI: {network.rssi_dbm:.1f} dBm | "
            f"BSSID: {network.bssid}"
        )

except Exception as exc:
    print(f"Scan failed: {exc}")