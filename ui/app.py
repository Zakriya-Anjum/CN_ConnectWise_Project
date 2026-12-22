"""Local web UI for ConnectWise. Run: python -m ui.app"""
import time

from flask import Flask, jsonify

from algorithms.connectwise import ConnectWiseAlgorithm
from algorithms.history import MeasurementHistory
from real_world.connectwise_service import DATABASE_PATH
from real_world.windows_wifi import get_wifi_snapshot

app = Flask(__name__, static_folder="static", static_url_path="")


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


@app.get("/api/status")
def status():
    try:
        current, networks = get_wifi_snapshot()
        return jsonify(current=current, networks=describe_networks(networks))
    except Exception as error:
        return jsonify(error=f"Wi-Fi scan failed: {error}"), 503


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
