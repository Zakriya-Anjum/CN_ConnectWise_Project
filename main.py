"""ConnectWise - Batch 1 demo: runs baseline Algorithms A, B and C on a scenario.

Usage:
    python main.py                 # run both scenarios
    python main.py --scenario 2    # run one scenario
    python main.py --seed 7 --jitter 0.05   # add seeded random variation
"""
import argparse

from simulation.scenario_runner import run_and_print

INTRO = """\
==============================================================================
 ConnectWise: Confidence-Aware Wi-Fi Network Selection (EE-353, Stage 2)
==============================================================================
 Batch 1: baseline algorithms only
   A = Fixed Priority   B = Strongest RSSI + Hysteresis   C = QoS Baseline
 (Algorithm D, the proposed confidence-aware method, is added in Batch 2.)
 All network values are ILLUSTRATIVE simulation values, not real measurements.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="ConnectWise baseline demo")
    parser.add_argument("--scenario", type=int, choices=[1, 2], default=None,
                        help="scenario to run (default: both)")
    parser.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    parser.add_argument("--jitter", type=float, default=0.0,
                        help="relative random variation of values, e.g. 0.05 (default 0 = exact table)")
    args = parser.parse_args()

    print(INTRO)
    for sid in ([args.scenario] if args.scenario else [1, 2]):
        run_and_print(sid, args.seed, args.jitter)
        print("\n")


if __name__ == "__main__":
    main()
