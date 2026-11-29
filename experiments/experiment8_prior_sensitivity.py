"""Experiment 8 - Q_prior definition sensitivity.

PRIMARY method D uses the global median prior (as submitted). The others are clearly labelled ALTERNATIVES
(algorithms/prior_variants.py) used for sensitivity only; they do not replace D. C is shown as reference.
"""
from __future__ import annotations

from algorithms.history import MeasurementHistory
from algorithms.prior_variants import FixedPriorHistory, PerCandidatePriorHistory, PerNetworkMeanPriorHistory
from experiments.cases import build_case
from experiments.common import RESULTS_DIR, algorithm_specs, d_spec, run_grid, save, summarise

CASES = ["stale:mild:dropped:30min", "stale:mild:dropped:2h", "stale:mild:unchanged:2h",
         "stale:severe:dropped:2h", "stale:severe:unchanged:2h", "noise:high", "dynamic"]
GROUP = ["case"]


def specs(_cond):
    return algorithm_specs(keys=["C"]) + [
        d_spec("D", "D: ConnectWise (global median prior, PRIMARY)", history_cls=MeasurementHistory),
        d_spec("D-fixed", "D-fixed: alt prior 0.5 (alternative)", history_cls=FixedPriorHistory),
        d_spec("D-percand", "D-percand: alt per-candidate median (alternative)", history_cls=PerCandidatePriorHistory),
        d_spec("D-netmean", "D-netmean: alt median of network means (alternative)", history_cls=PerNetworkMeanPriorHistory)]


def run(n_runs: int = 50, out_dir: str = RESULTS_DIR):
    raw = run_grid([{"case": c} for c in CASES], lambda c, s: build_case(c["case"], s), n_runs, specs_fn=specs)
    save(raw, summarise(raw, GROUP), "exp8_prior_sensitivity", out_dir)
    return raw


if __name__ == "__main__":
    run()
