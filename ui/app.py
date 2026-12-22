"""Local web UI for ConnectWise. Run: python -m ui.app"""
import csv
import threading
import time

from flask import Flask, jsonify, request

from algorithms.common import ClientView
from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.history import MeasurementHistory
from real_world.connectwise_service import DATABASE_PATH, collect_live_measurement
from real_world.windows_wifi import get_wifi_snapshot
from ui.rescan import request_scan

app = Flask(__name__, static_folder="static", static_url_path="")
measuring = threading.Lock()
RESULTS_DIR = DATABASE_PATH.parent / "results"
METRICS = ("poor_time_pct_mean", "unnecessary_switches_mean", "num_switches_mean",
           "decision_accuracy_pct_mean", "n_runs")


def describe_networks(networks):
    estimates = {}
    if DATABASE_PATH.exists():
        with MeasurementHistory(str(DATABASE_PATH)) as history:
            params = ConnectWiseAlgorithm(history=history).params
            known = {o.network_id for o in history.observations()}
            for name in known:
                estimates[name] = history.estimate(name, time.time(), params.tau_s, params.n0)
    rows = []
    for net in networks:
        past = estimates.get(net.network_id)
        rows.append({
            "id": net.network_id,
            "rssi": net.rssi_dbm,
            "signal": net.signal_percent,
            "channel": net.channel,
            "samples": past.num_observations if past else 0,
            "quality": past.q_hat if past else None,
            "confidence": past.confidence if past else None,
        })
    return rows


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/history")
def history_data():
    series = {}
    if DATABASE_PATH.exists():
        with MeasurementHistory(str(DATABASE_PATH)) as history:
            for o in history.observations():
                series.setdefault(o.network_id, []).append({"time": o.timestamp_s, "quality": o.quality})
    return jsonify(networks=series)


@app.get("/api/results")
def results():
    """Saved simulation summaries, unchanged. Columns before 'algorithm' name the condition."""
    experiments = []
    files = RESULTS_DIR.glob("exp*_summary.csv")
    for path in sorted(files, key=lambda p: int(p.name[3:].split("_")[0])):
        conditions = {}
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            keys = reader.fieldnames[:reader.fieldnames.index("algorithm")]
            for row in reader:
                label = ", ".join(f"{key}: {row[key]}" for key in keys)
                conditions.setdefault(label, []).append(
                    {"algorithm": row["algorithm"], **{m: row.get(m) or None for m in METRICS}})
        experiments.append({"name": path.stem.replace("_summary", "").replace("_", " "),
                            "conditions": conditions})
    return jsonify(experiments=experiments)


@app.get("/api/status")
def status():
    try:
        if request.args.get("rescan"):
            request_scan()
        current, networks = get_wifi_snapshot()
        return jsonify(current=current, networks=describe_networks(networks))
    except Exception as error:
        return jsonify(error=f"Wi-Fi scan failed: {error}"), 503


def run_measurement():
    current, _ = get_wifi_snapshot()
    if current is None:
        return jsonify(error="Not connected to Wi-Fi."), 409
    live, quality, raw = collect_live_measurement(current)
    if live is None:
        reason = (raw or {}).get("error") or "incomplete readings"
        return jsonify(error=f"Measurement failed, nothing saved: {reason}"), 502
    request_scan()  # the speed test leaves Windows' cached list nearly empty
    after, networks = get_wifi_snapshot()
    if after is None or after["ssid"] != current["ssid"]:
        return jsonify(error="Network changed during the test, nothing saved."), 409
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MeasurementHistory(str(DATABASE_PATH)) as history:
        history.add(network_id=current["ssid"], timestamp_s=time.time(),
                    quality=quality, source="real_live")
        view = ClientView(current_network_id=current["ssid"], scan=networks, live=live)
        decision = ConnectWiseAlgorithm(history=history).decide(view, now_s=time.time())
    return jsonify(network=current["ssid"], quality=quality,
                   latency=live.latency_ms, loss=live.packet_loss_pct,
                   download=live.throughput_mbps, upload=raw["upload_mbps"],
                   decision={"selected": decision.selected_network,
                             "switch": decision.switch_recommended,
                             "reason": decision.reason,
                             "current_quality": decision.values.get("q_current"),
                             "candidates": decision.values.get("candidates", []),
                             "params": {key: decision.values.get(key)
                                        for key in ("tau_s", "n0", "k", "m0", "p_sw", "q_prior")}})


@app.post("/api/measure")
def measure():
    if not request.is_json:
        return jsonify(error="JSON request required."), 415
    if not measuring.acquire(blocking=False):
        return jsonify(error="A measurement is already running."), 409
    try:
        return run_measurement()
    except Exception as error:
        return jsonify(error=f"Measurement failed: {error}"), 500
    finally:
        measuring.release()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
