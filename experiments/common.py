"""Shared experiment machinery: algorithm line-up, run loop, CSV output, summaries.

Line-up (same scenario, same noise, same seed for every algorithm):
  A  Fixed Priority                B  Strongest RSSI + hysteresis
  C  QoS baseline, fixed margin    D  ConnectWise (proposal; Stage 1 equations and defaults, UNCHANGED)
  D0 ABLATION: same history but no age decay and no confidence margin (tau -> infinity, k = 0)
  D+P  D + persistence of 2 cycles   (EXTENSION)
  DR   D + contradiction reset       (EXTENSION, see algorithms/connectwise_reset.py)
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import pandas as pd

from algorithms.connectwise import ConnectWiseAlgorithm, ConnectWiseParams
from algorithms.connectwise_reset import ConnectWiseResetAlgorithm
from algorithms.fixed_priority import FixedPriorityAlgorithm
from algorithms.history import MeasurementHistory
from algorithms.qos_baseline import QosBaselineAlgorithm
from algorithms.rssi_hysteresis import RssiHysteresisAlgorithm
from simulation.metrics import compute_metrics
from simulation.network_generator import CAMPUS, HOTSPOT, LIBRARY
from simulation.timeline import TimelineConfig, generate_noise, run_timeline, seed_history

RESULTS_DIR = os.path.join("data", "results")
BASE_SEED = 2026
CORE_METRICS = ["poor_time_pct", "num_switches", "unnecessary_switches", "decision_accuracy_pct",
                "decision_accuracy_tol_pct", "recovery_time_s", "unrecovered_events",
                "interruption_total_s", "probes_per_hour"]
OPTIONAL_METRICS = ["reset_events"]        # only present for the D-R extension
METRICS = CORE_METRICS
NO_DECAY_TAU_MINUTES = 1.0e9               # effectively infinite tau for the D0 ablation


@dataclass(frozen=True)
class AlgSpec:
    key: str
    uses_history: bool
    build: Callable                        # (history, config) -> algorithm instance
    history_cls: type = MeasurementHistory


def d_spec(key: str, name: str, d_kw: Optional[Dict] = None, history_cls: type = MeasurementHistory,
           overrides: Optional[Dict] = None, dr_threshold: Optional[float] = None) -> AlgSpec:
    """Spec for a D-family algorithm. d_kw = ConnectWiseParams overrides (e.g. t_hold_s, tau_minutes, k);
    `overrides` win over d_kw; T_int always comes from the simulated interruption."""
    def build(h, cfg: TimelineConfig):
        params = ConnectWiseParams(**{"t_int_s": cfg.interruption_s, "qos": cfg.qos,
                                      **(d_kw or {}), **(overrides or {})})
        if dr_threshold is not None:
            return ConnectWiseResetAlgorithm(h, params, reset_threshold=dr_threshold, name=name)
        return ConnectWiseAlgorithm(h, params, name)
    return AlgSpec(key, True, build, history_cls)


def dr_spec(delta: float, d_kw: Optional[Dict] = None) -> AlgSpec:
    return d_spec(f"DR-{delta:g}", f"DR-{delta:g}: ConnectWise + contradiction reset (d={delta:g}, extension)",
                  d_kw, dr_threshold=delta)


def algorithm_specs(d_kw: Optional[Dict] = None, history_cls: type = MeasurementHistory,
                    keys: Optional[Sequence[str]] = None) -> List[AlgSpec]:
    specs = [
        AlgSpec("A", False, lambda h, c: FixedPriorityAlgorithm([CAMPUS, LIBRARY, HOTSPOT])),
        AlgSpec("B", False, lambda h, c: RssiHysteresisAlgorithm(5.0)),
        AlgSpec("C", False, lambda h, c: QosBaselineAlgorithm(c.qos, 0.5, 5.0)),
        d_spec("D", "D: ConnectWise", d_kw, history_cls),
        d_spec("D0", "D0: History, no decay (ablation)", d_kw, history_cls,
               overrides={"tau_minutes": NO_DECAY_TAU_MINUTES, "k": 0.0}),
        d_spec("D+P", "D+P: ConnectWise + persistence 2", d_kw, history_cls, overrides={"persistence_cycles": 2}),
        dr_spec(0.15, d_kw),
    ]
    specs[-1] = AlgSpec("DR", True, specs[-1].build, history_cls)
    if keys is None:
        keys = ["A", "B", "C", "D", "D0", "D+P"]          # DR is an extension: only in experiments that ask for it
    return [s for k in keys for s in specs if s.key == k]


def run_one(spec: AlgSpec, config: TimelineConfig, noise) -> tuple:
    """Run one algorithm once; returns (name, metrics dict, RunResult, algorithm instance)."""
    history = None
    if spec.uses_history:
        history = spec.history_cls()
        seed_history(history, config.history_seeds)
    alg = spec.build(history, config)
    result = run_timeline(config, alg, noise, history)
    metrics = compute_metrics(result, config)
    metrics["reset_events"] = getattr(alg, "reset_events", float("nan"))
    if history is not None:
        history.close()
    return alg.name, metrics, result, alg


def run_grid(conditions: Sequence[Dict], build_config: Callable[[Dict, int], TimelineConfig], n_runs: int,
             base_seed: int = BASE_SEED, specs_fn: Optional[Callable[[Dict], List[AlgSpec]]] = None) -> pd.DataFrame:
    """Every condition x run x algorithm. Seed = base_seed + run index (identical for all algorithms and
    conditions: conditions differ only by their parameters)."""
    rows = []
    for cond in conditions:
        specs = specs_fn(cond) if specs_fn else algorithm_specs()
        for i in range(n_runs):
            seed = base_seed + i
            config = build_config(cond, seed)
            noise = generate_noise(config, seed)
            for spec in specs:
                name, metrics, _, _ = run_one(spec, config, noise)
                rows.append({**cond, "run": i, "seed": seed, "algorithm": name, **metrics})
    return pd.DataFrame(rows)


def summarise(raw: pd.DataFrame, group_cols: Sequence[str]) -> pd.DataFrame:
    """Mean, std and 95 % CI half-width of every metric per condition x algorithm. A metric that is not
    applicable (all NaN, e.g. recovery time when no events are defined) stays NaN (N/A), never 0."""
    cols = list(CORE_METRICS) + [m for m in OPTIONAL_METRICS if m in raw and raw[m].notna().any()]
    grouped = raw.groupby(list(group_cols) + ["algorithm"], sort=False)[cols]
    mean, std, n = grouped.mean(), grouped.std(ddof=1), grouped.size()
    std = std.mask(n.eq(1), 0.0, axis=0).where(mean.notna())      # n=1 -> std 0; N/A stays N/A
    out = mean.add_suffix("_mean").join(std.add_suffix("_std"))
    out["n_runs"] = n
    for m in cols:
        out[m + "_ci95"] = 1.96 * out[m + "_std"] / out["n_runs"] ** 0.5
    return out.reset_index()


def save(raw: pd.DataFrame, summary: pd.DataFrame, name: str, out_dir: str = RESULTS_DIR) -> None:
    os.makedirs(out_dir, exist_ok=True)
    raw.to_csv(os.path.join(out_dir, f"{name}_raw.csv"), index=False)
    summary.to_csv(os.path.join(out_dir, f"{name}_summary.csv"), index=False)


def rng_for(seed: int, salt: int = 0) -> random.Random:
    """Separate stream for history-seed noise (independent of the measurement-noise stream)."""
    return random.Random(seed * 7919 + 13 + salt)
