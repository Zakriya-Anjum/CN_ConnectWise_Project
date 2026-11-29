"""Scenario runner: feeds the same ClientView to Algorithms A, B and C.

Ground truth (true QoS of every network) is used ONLY here, by the evaluator, to
report which network is actually best. Algorithms never see it.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from algorithms.common import Decision
from algorithms.fixed_priority import FixedPriorityAlgorithm
from algorithms.qos_baseline import QosBaselineAlgorithm, QosConfig, compute_qos_score
from algorithms.rssi_hysteresis import RssiHysteresisAlgorithm
from simulation.network_generator import CAMPUS, HOTSPOT, LIBRARY, Scenario, load_scenario

DEFAULT_PRIORITY = [CAMPUS, LIBRARY, HOTSPOT]


def build_baselines():
    """Create A, B and C with their default settings."""
    return [FixedPriorityAlgorithm(DEFAULT_PRIORITY),
            RssiHysteresisAlgorithm(threshold_db=5.0),
            QosBaselineAlgorithm(QosConfig(), qos_threshold=0.5, hysteresis_db=5.0)]


def ground_truth_scores(scenario: Scenario, cfg: QosConfig = QosConfig()) -> Dict[str, float]:
    """EVALUATOR ONLY: true QoS score of each available network."""
    return {n.network_id: compute_qos_score(n.throughput_mbps, n.packet_loss_pct,
                                            n.latency_ms, n.rssi_dbm, cfg)
            for n in scenario.networks if n.available}


def ground_truth_best(scenario: Scenario, cfg: QosConfig = QosConfig()) -> Optional[str]:
    """EVALUATOR ONLY: id of the truly best available network."""
    scores = ground_truth_scores(scenario, cfg)
    return max(scores, key=scores.get) if scores else None


def run_scenario(scenario: Scenario, algorithms: Optional[Sequence] = None) -> List[Decision]:
    """Run every algorithm on the same ClientView and return their decisions."""
    algorithms = list(algorithms) if algorithms is not None else build_baselines()
    view = scenario.client_view()          # the only thing algorithms receive
    return [alg.decide(view) for alg in algorithms]


def format_scenario(scenario: Scenario) -> str:
    cfg = QosConfig()
    lines = [f"Scenario {scenario.scenario_id}: {scenario.title}", f"  {scenario.description}",
             f"  Currently connected to: {scenario.current_network_id}", "",
             f"  {'ID':<9}{'Name':<16}{'RSSI':>9}{'TP(Mbps)':>10}{'Lat(ms)':>9}{'Loss%':>7}{'Avail':>7}{'TrueQ':>8}",
             "  " + "-" * 75]
    for n in scenario.networks:
        q = compute_qos_score(n.throughput_mbps, n.packet_loss_pct, n.latency_ms, n.rssi_dbm, cfg)
        lines.append(f"  {n.network_id:<9}{n.name:<16}{n.rssi_dbm:>9.1f}{n.throughput_mbps:>10.2f}"
                     f"{n.latency_ms:>9.1f}{n.packet_loss_pct:>7.2f}{str(n.available):>7}{q:>8.3f}")
    lines.append("  (TrueQ = ground truth, shown for the evaluator only; algorithms do not see it.)")
    return "\n".join(lines)


def format_decisions(scenario: Scenario, decisions: List[Decision]) -> str:
    best = ground_truth_best(scenario)
    lines = ["Algorithm decisions", "-" * 79]
    for d in decisions:
        action = f"SWITCH -> {d.selected_network}" if d.switch_recommended else f"STAY on {d.selected_network}"
        lines += [f"{d.algorithm}", f"  Decision : {action}", f"  Reason   : {d.reason}"]
    lines += ["", "Comparison (evaluator view)", "-" * 79,
              f"  {'Algorithm':<34}{'Ends up on':<14}{'Matches truth-best?'}"]
    for d in decisions:
        ends_on = d.selected_network if d.selected_network else "-"
        lines.append(f"  {d.algorithm:<34}{ends_on:<14}{'YES' if ends_on == best else 'no'}")
    lines.append(f"  Ground-truth best network (highest true Q): {best}")
    return "\n".join(lines)


def run_and_print(scenario_id: int, seed: int = 42, jitter: float = 0.0) -> None:
    scenario = load_scenario(scenario_id, seed, jitter)
    print(format_scenario(scenario))
    print()
    print(format_decisions(scenario, run_scenario(scenario)))


# =====================================================================================
# Batch 2 additions (Batch 1 functions above are unchanged)
# =====================================================================================
from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams  # noqa: E402
from algorithms.history import MeasurementHistory  # noqa: E402


def demo_history(scenario: Scenario, age_s: float = 600.0, n_obs: int = 3, spacing_s: float = 60.0,
                 cfg: QosConfig = QosConfig()) -> MeasurementHistory:
    """DEMO ONLY: pretend each network was measured n_obs times, the newest age_s seconds ago, at its
    current true quality (noise-free). The experiments use noisy seeds instead (see experiments/)."""
    history = MeasurementHistory()
    for n in scenario.networks:
        q = compute_qos_score(n.throughput_mbps, n.packet_loss_pct, n.latency_ms, n.rssi_dbm, cfg)
        for j in range(n_obs):
            history.add(n.network_id, -(age_s + j * spacing_s), q, source="demo")
    return history


def build_all_algorithms(scenario: Scenario, params: Optional[ConnectWiseParams] = None):
    """A, B, C (Batch 1) plus D (ConnectWise) with demo history; decisions are made at t = 0 s."""
    return build_baselines() + [ConnectWiseAlgorithm(demo_history(scenario), params)]


def run_scenario_all(scenario: Scenario, params: Optional[ConnectWiseParams] = None) -> List[Decision]:
    """Run A, B, C and D on the same ClientView."""
    view = scenario.client_view()
    return [alg.decide(view) for alg in build_all_algorithms(scenario, params)]


def run_and_print_all(scenario_id: int, seed: int = 42, jitter: float = 0.0) -> None:
    scenario = load_scenario(scenario_id, seed, jitter)
    print(format_scenario(scenario))
    print("\n  (D uses demo history: 3 noise-free observations per network, newest 10 min old.)\n")
    print(format_decisions(scenario, run_scenario_all(scenario)))
