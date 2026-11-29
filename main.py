"""ConnectWise demo: runs Algorithms A, B, C (baselines) and D (ConnectWise) on a scenario.

Usage:
    python main.py                 # run both scenarios
    python main.py --scenario 2    # run one scenario
    python main.py --seed 7 --jitter 0.05   # add seeded random variation
    python main.py --baselines-only         # Batch 1 behaviour (A, B, C only)
    python main.py --experiments            # run all experiments (CSV files in data/results)
"""
import argparse

from simulation.scenario_runner import run_and_print, run_and_print_all

INTRO = """\
==============================================================================
 ConnectWise: Confidence-Aware Wi-Fi Network Selection (EE-353, Stage 2)
==============================================================================
 A = Fixed Priority   B = Strongest RSSI + Hysteresis   C = QoS Baseline
 D = ConnectWise (confidence-aware, age-decayed history)  <- our proposal
 All network values are ILLUSTRATIVE simulation values, not real measurements.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="ConnectWise baseline demo")
    parser.add_argument("--scenario", type=int, choices=[1, 2], default=None,
                        help="scenario to run (default: both)")
    parser.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    parser.add_argument("--jitter", type=float, default=0.0,
                        help="relative random variation of values, e.g. 0.05 (default 0 = exact table)")
    parser.add_argument("--baselines-only", action="store_true", help="run only A, B, C (Batch 1 demo)")
    parser.add_argument("--experiments", action="store_true", help="run all experiments instead of the demo")
    parser.add_argument("--runs", type=int, default=100, help="runs per condition for --experiments")
    args = parser.parse_args()

    if args.experiments:
        from experiments.run_all import run_all
        run_all(args.runs, max(1, args.runs // 2))
        return
    print(INTRO)
    runner = run_and_print if args.baselines_only else run_and_print_all
    for sid in ([args.scenario] if args.scenario else [1, 2]):
        runner(sid, args.seed, args.jitter)
        print("\n")


if __name__ == "__main__":
    main()
