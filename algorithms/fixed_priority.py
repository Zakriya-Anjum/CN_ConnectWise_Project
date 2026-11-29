"""Algorithm A - Fixed Priority.

Rule: walk a predefined priority list and pick the first network that is
currently available. Actual QoS and RSSI are ignored. Networks that are not in
the priority list are never selected (documented assumption).
"""
from __future__ import annotations

from typing import List, Sequence

from algorithms.common import ClientView, Decision


class FixedPriorityAlgorithm:
    name = "A: Fixed Priority"

    def __init__(self, priority_order: Sequence[str]) -> None:
        if not priority_order:
            raise ValueError("priority_order must contain at least one network id")
        self.priority_order: List[str] = list(priority_order)

    def decide(self, view: ClientView) -> Decision:
        available_ids = {e.network_id for e in view.available_entries()}
        current = view.current_network_id
        values = {"priority_order": self.priority_order, "available": sorted(available_ids)}

        chosen = next((nid for nid in self.priority_order if nid in available_ids), None)

        if chosen is None:
            return Decision(self.name, current, None, False,
                            "No network from the priority list is available.", values)
        if chosen == current:
            return Decision(self.name, current, chosen, False,
                            f"Current network '{chosen}' is already the highest-priority available network.",
                            values)
        skipped = self.priority_order[:self.priority_order.index(chosen)]
        extra = f" (higher-priority {skipped} unavailable)" if skipped else ""
        return Decision(self.name, current, chosen, True,
                        f"Highest-priority available network is '{chosen}'{extra}.", values)
