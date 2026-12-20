"""Collect real-world Wi-Fi measurements on Windows and save QoS history."""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

from algorithms.common import LiveMeasurement
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import compute_qos_score
from real_world.windows_wifi import get_wifi_snapshot


def measure_ping(host: str = "1.1.1.1", count: int = 20) -> dict:
    """Measure average latency and packet loss using Windows ping."""
    result = subprocess.run(
        ["ping", host, "-n", str(count)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=count * 2 + 10,
    )

    output = result.stdout

    # Windows may report time<1ms or time=34ms.
    times = re.findall(r"time[=<]\s*(\d+)\s*ms", output, re.IGNORECASE)

    received = len(times)
    lost = max(0, count - received)

    if received == 0:
        raise RuntimeError(f"No ping replies received from {host}.\n{output}")

    latencies = [float(value) for value in times]

    return {
        "host": host,
        "sent": count,
        "received": received,
        "packet_loss_pct": (lost / count) * 100.0,
        "latency_ms": sum(latencies) / len(latencies),
        "min_latency_ms": min(latencies),
        "max_latency_ms": max(latencies),
    }


def measure_speedtest() -> dict:
    """Measure throughput automatically, or accept browser results."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "speedtest", "--secure", "--simple"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )

        output = result.stdout + "\n" + result.stderr

        if result.returncode != 0:
            raise RuntimeError("Automated speed test failed.")

        download = re.search(
            r"Download:\s*([\d.]+)\s*Mbit/s", output, re.IGNORECASE
        )
        upload = re.search(
            r"Upload:\s*([\d.]+)\s*Mbit/s", output, re.IGNORECASE
        )

        if not download or not upload:
            raise RuntimeError("Could not parse speed-test results.")

        return {
            "download_mbps": float(download.group(1)),
            "upload_mbps": float(upload.group(1)),
            "source": "automated",
        }

    except (RuntimeError, subprocess.SubprocessError):
        print("\nAutomated speed test unavailable.")
        print("Enter the results from your browser-based Speedtest.")

        download = float(input("Download speed (Mbps): "))
        upload = float(input("Upload speed (Mbps): "))

        if download < 0 or upload < 0:
            raise ValueError("Speeds cannot be negative.")

        return {
            "download_mbps": download,
            "upload_mbps": upload,
            "source": "manual_browser",
        }


def collect_measurement(
    db_path: str = "data/real_world_history.db",
    ping_host: str = "1.1.1.1",
    ping_count: int = 20,
) -> dict:
    """Measure the current Wi-Fi network and save its QoS observation."""

    current_before, _ = get_wifi_snapshot()

    if current_before is None:
        raise RuntimeError("The laptop is not connected to a Wi-Fi network.")

    network_id = current_before["ssid"]
    rssi_dbm = current_before["rssi_dbm"]

    if rssi_dbm is None:
        raise RuntimeError("Could not read the current Wi-Fi RSSI.")

    print(f"\nConnected network: {network_id}")
    print(f"RSSI: {rssi_dbm:.1f} dBm")

    print("\nMeasuring latency and packet loss...")
    ping = measure_ping(ping_host, ping_count)

    print("Measuring download and upload speed...")
    speed = measure_speedtest()

    # Verify that Windows is still connected to the same SSID.
    current_after, _ = get_wifi_snapshot()

    if current_after is None or current_after["ssid"] != network_id:
        raise RuntimeError(
            "Wi-Fi connection changed during measurement. "
            "Results were not saved."
        )

    # Build the same live-measurement object used by our algorithms.
    live = LiveMeasurement(
        network_id=network_id,
        rssi_dbm=float(rssi_dbm),
        throughput_mbps=speed["download_mbps"],
        latency_ms=ping["latency_ms"],
        packet_loss_pct=ping["packet_loss_pct"],
    )

    # Reuse the project's existing QoS scoring formula.
    quality = compute_qos_score(
        throughput_mbps=live.throughput_mbps,
        loss_pct=live.packet_loss_pct,
        latency_ms=live.latency_ms,
        rssi_dbm=live.rssi_dbm,
    )

    timestamp = time.time()

    # Save one observation for this measurement session.
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    with MeasurementHistory(db_path) as history:
        history.add(
            network_id=network_id,
            timestamp_s=timestamp,
            quality=quality,
            source=f"real_world_{speed['source']}",
        )
        saved_count = history.count(network_id)

    return {
        "network": network_id,
        "bssid": current_before.get("bssid"),
        "rssi_dbm": live.rssi_dbm,
        "latency_ms": ping["latency_ms"],
        "min_latency_ms": ping["min_latency_ms"],
        "max_latency_ms": ping["max_latency_ms"],
        "packet_loss_pct": ping["packet_loss_pct"],
        "download_mbps": speed["download_mbps"],
        "upload_mbps": speed["upload_mbps"],
        "qos_score": quality,
        "timestamp": timestamp,
        "history_observations": saved_count,
        "throughput_source": speed["source"],
    }


def main() -> None:
    """Run one measurement session and display its results."""
    try:
        result = collect_measurement()

        print("\n========== REAL-WORLD MEASUREMENT ==========")
        print(f"Network:       {result['network']}")
        print(f"RSSI:          {result['rssi_dbm']:.1f} dBm")
        print(f"Latency:       {result['latency_ms']:.2f} ms")
        print(f"Latency range: {result['min_latency_ms']:.0f}–"
              f"{result['max_latency_ms']:.0f} ms")
        print(f"Packet loss:   {result['packet_loss_pct']:.1f}%")
        print(f"Download:      {result['download_mbps']:.2f} Mbps")
        print(f"Upload:        {result['upload_mbps']:.2f} Mbps")
        print(f"QoS score:     {result['qos_score']:.4f} / 1.0000")
        print(f"Saved samples: {result['history_observations']}")
        print("============================================")

    except (RuntimeError, subprocess.SubprocessError) as error:
        print(f"\nMeasurement failed: {error}")


if __name__ == "__main__":
    main()