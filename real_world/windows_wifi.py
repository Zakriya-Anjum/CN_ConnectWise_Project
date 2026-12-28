
"""Read nearby Wi-Fi networks and the current connection on Windows."""

from __future__ import annotations
from real_world.windows_native_scan import request_fresh_scan

import re
import subprocess
from typing import Optional

from algorithms.common import ScanEntry


def run_netsh(arguments: list[str]) -> str:
    """Run a Windows netsh WLAN command and return its output."""
    result = subprocess.run(
        ["netsh", *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return result.stdout


def parse_connected_interface(output: str) -> Optional[dict]:
    """Extract the currently connected Wi-Fi details."""
    fields = {}

    for line in output.splitlines():
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip()

    if fields.get("state", "").lower() != "connected":
        return None

    ssid = fields.get("ssid")
    if not ssid:
        return None

    rssi_match = re.search(r"-?\d+", fields.get("rssi", ""))
    signal_match = re.search(r"\d+", fields.get("signal", ""))

    rssi = float(rssi_match.group()) if rssi_match else None
    signal = int(signal_match.group()) if signal_match else None
    # Windows 10 netsh has no Rssi line, so estimate it from Signal %
    estimated = rssi is None and signal is not None
    if estimated:
        rssi = signal_percent_to_dbm(signal)

    return {
        "ssid": ssid,
        "bssid": fields.get("ap bssid"),
        "rssi_dbm": rssi,
        "rssi_estimated": estimated,
        "signal_percent": signal,
        "band": fields.get("band"),
        "channel": fields.get("channel"),
    }


def signal_percent_to_dbm(signal_percent: int) -> float:
    """Approximate RSSI from Windows scan signal quality.

    This is an estimate, not a direct dBm measurement.
    """
    signal_percent = max(0, min(100, signal_percent))
    return (signal_percent / 2.0) - 100.0


def parse_network_scan(
    output: str,
    current: Optional[dict] = None,
) -> list[ScanEntry]:
    """Parse nearby Wi-Fi networks and available access point information.

    When multiple access points advertise the same SSID, retain the
    strongest reported access point and its associated information.
    """

    networks = {}
    current_ssid = None
    current_ap = None

    def save_ap():
        if not current_ssid or not current_ap:
            return

        if current_ap["signal_percent"] is None:
            return

        previous = networks.get(current_ssid)

        if (
            previous is None
            or current_ap["signal_percent"] > previous["signal_percent"]
        ):
            networks[current_ssid] = current_ap.copy()

    for line in output.splitlines():

        # Start of a new SSID.
        ssid_match = re.match(
            r"^\s*SSID\s+\d+\s*:\s*(.*)$",
            line,
            re.I,
        )

        if ssid_match:
            save_ap()
            current_ssid = ssid_match.group(1).strip()
            current_ap = None
            continue

        # Start of a new access point under the current SSID.
        bssid_match = re.match(
            r"^\s*BSSID\s+\d+\s*:\s*(.*)$",
            line,
            re.I,
        )

        if bssid_match and current_ssid:
            save_ap()

            current_ap = {
                "bssid": bssid_match.group(1).strip(),
                "signal_percent": None,
                "band": None,
                "channel": None,
                "connected_stations": None,
                "channel_utilization_pct": None,
            }
            continue

        if not current_ap or ":" not in line:
            continue

        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "signal":
            match = re.search(r"\d+", value)
            if match:
                current_ap["signal_percent"] = int(match.group())

        elif key == "band":
            current_ap["band"] = value

        elif key == "channel":
            match = re.search(r"\d+", value)
            if match:
                current_ap["channel"] = int(match.group())

        elif key == "connected stations":
            match = re.search(r"\d+", value)
            if match:
                current_ap["connected_stations"] = int(match.group())

        elif key == "channel utilization":
            # Windows may display both the raw 0-255 value and percentage.
            match = re.search(
                r"\((\d+(?:\.\d+)?)\s*%\)",
                value,
            )

            if match:
                current_ap["channel_utilization_pct"] = float(match.group(1))
            else:
                raw = re.search(r"\d+", value)

                if raw:
                    raw_value = int(raw.group())

                    current_ap["channel_utilization_pct"] = (
                        raw_value / 255.0 * 100.0
                    )

    # Save the final access point.
    save_ap()

    entries = []

    for ssid, ap in networks.items():
        signal_percent = ap["signal_percent"]

        # Scan signal percentage gives us an approximate RSSI.
        rssi = signal_percent_to_dbm(signal_percent)

        # Prefer direct RSSI from Windows for the connected access point.
        if current and ssid == current["ssid"]:
            current_bssid = (current.get("bssid") or "").lower()
            scanned_bssid = (ap.get("bssid") or "").lower()

            if current_bssid == scanned_bssid:
                if current.get("rssi_dbm") is not None:
                    rssi = current["rssi_dbm"]

        entries.append(
            ScanEntry(
                network_id=ssid,
                name=ssid,
                rssi_dbm=rssi,
                available=True,
                bssid=ap["bssid"],
                signal_percent=signal_percent,
                band=ap["band"],
                channel=ap["channel"],
                connected_stations=ap["connected_stations"],
                channel_utilization_pct=ap["channel_utilization_pct"],
            )
        )

    return sorted(
        entries,
        key=lambda entry: (-entry.rssi_dbm, entry.network_id),
    )


def get_wifi_snapshot() -> tuple[Optional[dict], list[ScanEntry]]:
    """Return current connection details and the nearby Wi-Fi scan."""
    interface_output = run_netsh(["wlan", "show", "interfaces"])
    scan_output = run_netsh(["wlan", "show", "networks", "mode=bssid"])

    current = parse_connected_interface(interface_output)
    networks = parse_network_scan(scan_output, current)

    return current, networks


def get_fresh_wifi_snapshot(
    timeout_s: float = 30.0,
) -> tuple[Optional[dict], list[ScanEntry], float]:
    """Request a fresh native Wi-Fi scan and retrieve its results.

    Returns:
        current: Connected interface information.
        networks: Nearby networks from the completed scan.
        scan_duration_s: Time taken by the native scan.
    """
    scan_result = request_fresh_scan(timeout_s=timeout_s)

    interface_output = run_netsh(["wlan", "show", "interfaces"])
    scan_output = run_netsh(["wlan", "show", "networks", "mode=bssid"])

    current = parse_connected_interface(interface_output)
    networks = parse_network_scan(scan_output, current)

    return current, networks, scan_result.duration_s