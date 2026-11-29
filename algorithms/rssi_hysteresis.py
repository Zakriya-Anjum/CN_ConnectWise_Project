"""Algorithm B - Strongest RSSI with hysteresis.

Rule: find the available network with the strongest RSSI. Switch only if it is
at least ``threshold_db`` stronger than the current network.
RSSI is in dBm (negative); improvement = candidate_rssi - current_rssi, e.g.
-52 - (-60) = +8 dB.
"""
from __future__ import annotations

from algorithms.common import ClientView, Decision, strongest


class RssiHysteresisAlgorithm:
    name = "B: Strongest RSSI + Hysteresis"

    def __init__(self, threshold_db: float = 5.0) -> None:
        if threshold_db < 0:
            raise ValueError("threshold_db must be >= 0")
        self.threshold_db = threshold_db

    def decide(self, view: ClientView) -> Decision:
        current = view.current_network_id
        best = strongest(view.available_entries())
        values = {"threshold_db": self.threshold_db}

        if best is None:
            return Decision(self.name, current, None, False,
                            "No available networks to choose from.", values)

        # Not connected, or current network lost: join the strongest one.
        if not view.current_is_usable():
            values["best_rssi_dbm"] = best.rssi_dbm
            return Decision(self.name, current, best.network_id, True,
                            "No usable current network; joining the strongest available one.", values)

        current_rssi = view.scan_entry(current).rssi_dbm
        improvement = best.rssi_dbm - current_rssi
        values.update(current_rssi_dbm=current_rssi, best_candidate=best.network_id,
                      best_rssi_dbm=best.rssi_dbm, improvement_db=improvement)

        if best.network_id == current:
            return Decision(self.name, current, current, False,
                            "Current network already has the strongest RSSI.", values)
        if improvement >= self.threshold_db:
            return Decision(self.name, current, best.network_id, True,
                            f"'{best.network_id}' is {improvement:.1f} dB stronger "
                            f"(>= {self.threshold_db:.1f} dB threshold).", values)
        return Decision(self.name, current, current, False,
                        f"Best candidate '{best.network_id}' is only {improvement:.1f} dB stronger "
                        f"(< {self.threshold_db:.1f} dB threshold); staying.", values)
