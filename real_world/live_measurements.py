
"""Measure live network performance on Windows."""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Optional


def measure_ping(
    target: str = "1.1.1.1",
    count: int = 20,
    timeout_ms: int = 2000,
) -> dict:
    """Measure latency and packet loss using Windows ping."""

    if count <= 0:
        raise ValueError("count must be greater than zero")

    if timeout_ms <= 0:
        raise ValueError("timeout_ms must be greater than zero")

    result = subprocess.run(
        [
            "ping",
            "-n",
            str(count),
            "-w",
            str(timeout_ms),
            target,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=(count * timeout_ms / 1000) + 10,
    )

    output = result.stdout

    packet_match = re.search(
        r"Sent\s*=\s*(\d+).*?Received\s*=\s*(\d+).*?Lost\s*=\s*(\d+)",
        output,
        re.I | re.S,
    )

    if not packet_match:
        raise RuntimeError(
            f"Could not parse ping statistics:\n{output}"
        )

    sent = int(packet_match.group(1))
    received = int(packet_match.group(2))
    lost = int(packet_match.group(3))

    packet_loss_pct = (
        (lost / sent) * 100.0 if sent else 100.0
    )

    latency_match = re.search(
        r"Average\s*=\s*(\d+)\s*ms",
        output,
        re.I,
    )

    minimum_match = re.search(
        r"Minimum\s*=\s*(\d+)\s*ms",
        output,
        re.I,
    )

    maximum_match = re.search(
        r"Maximum\s*=\s*(\d+)\s*ms",
        output,
        re.I,
    )

    return {
        "target": target,
        "sent": sent,
        "received": received,
        "lost": lost,
        "packet_loss_pct": packet_loss_pct,
        "latency_ms": (
            float(latency_match.group(1))
            if latency_match else None
        ),
        "minimum_latency_ms": (
            float(minimum_match.group(1))
            if minimum_match else None
        ),
        "maximum_latency_ms": (
            float(maximum_match.group(1))
            if maximum_match else None
        ),
    }


def measure_throughput() -> dict:
    """Measure download and upload throughput using speedtest-cli."""

    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "speedtest",
                "--secure",
                "--simple",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip() or result.stdout.strip()
            )

        output = result.stdout

        ping_match = re.search(
            r"Ping:\s*([\d.]+)\s*ms",
            output,
            re.I,
        )

        download_match = re.search(
            r"Download:\s*([\d.]+)\s*Mbit/s",
            output,
            re.I,
        )

        upload_match = re.search(
            r"Upload:\s*([\d.]+)\s*Mbit/s",
            output,
            re.I,
        )

        if not download_match or not upload_match:
            raise RuntimeError(
                f"Could not parse speedtest output:\n{output}"
            )

        return {
            "speedtest_ping_ms": (
                float(ping_match.group(1))
                if ping_match else None
            ),
            "download_mbps": float(download_match.group(1)),
            "upload_mbps": float(upload_match.group(1)),
            "error": None,
        }

    except (
        subprocess.TimeoutExpired,
        subprocess.SubprocessError,
        RuntimeError,
    ) as error:
        return {
            "speedtest_ping_ms": None,
            "download_mbps": None,
            "upload_mbps": None,
            "error": str(error),
        }


def measure_live_network() -> dict:
    """Collect ping and throughput measurements."""

    measurements = measure_ping()
    throughput = measure_throughput()

    measurements.update(throughput)

    return measurements


if __name__ == "__main__":
    measurements = measure_live_network()

    print("\nLIVE NETWORK MEASUREMENTS")
    print("=" * 35)

    for key, value in measurements.items():
        print(f"{key}: {value}")
