# ConnectWise
**Confidence-Aware Wi-Fi Network Selection Using Age-Decayed Measurement History**
EE-353 Computer Networks, NUST (BESE-16A) - Muhammad Zakriya Anjum, Muhammad Asad Ullah

## Overview
A laptop often sees several Wi-Fi networks (campus, library, phone hotspot). The strongest RSSI is not always the
best connection, a client can only measure the network it is connected to, stored measurements of other networks
grow stale, and switching interrupts connectivity. ConnectWise improves the QoS-aware handover rule of Chu et al.
(Sensors, 2023) with ONE change: stored measurements of candidate networks are trusted less as they age, and the
switching margin grows when confidence is low. We do not claim that multi-attribute scoring or history are new.

**All results in this repository come from a simulation with illustrative values. They are not real Wi-Fi measurements.**

## Status
- [x] Batch 1: data model, scenarios, Algorithms A, B, C, runner, 28 tests
- [x] Batch 2: measurement history (SQLite), Algorithm D, time-based simulator, 6 experiments, CSVs, graphs, 81 tests
- [x] Batch 2b (after the technical audit): logging policy, N/A-aware reporting, switching-cost grid, tau/k and prior
      sensitivity, logging-policy comparison, D-R extension study (experiments 7-10), 106 tests
- [ ] Stage 3: real Wi-Fi validation (Experiment 4 of the proposal), parameter sweeps, final report, demo video

## Folder structure
```
algorithms/   common.py  fixed_priority.py  rssi_hysteresis.py  qos_baseline.py   (Batch 1, unchanged)
              history.py  connectwise.py                                            (Batch 2: history + Algorithm D)
              connectwise_reset.py  prior_variants.py                                 (Batch 2b EXTENSIONS, separate from D)
simulation/   network_generator.py  scenario_runner.py                              (Batch 1; runner has additive D support)
              timeline.py  metrics.py  experiment_scenarios.py                      (Batch 2)
              logging_policy.py                                                     (Batch 2b)
experiments/  common.py  cases.py  experiment1..10_*.py  run_all.py
visualization/generate_graphs.py
data/results/ CSV files, summary.txt, graphs/  (current, default logging policy per_visit)
data/results_batch2_original/   ORIGINAL Batch 2 results (every probe stored) kept for comparison
tests/        test_baselines.py (28)  test_history.py  test_connectwise.py  test_simulation.py
              test_logging_policy.py  test_extensions_and_reporting.py
main.py  requirements.txt  README.md  .gitignore
```

## Setup (Windows 11, PowerShell, from the project folder)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```
If activation is blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.

## Run
```powershell
python main.py                           # demo: A, B, C, D on both scenarios
python main.py --baselines-only          # Batch 1 demo (A, B, C)
python -m experiments.run_all            # 10 experiments: 100 runs/cell (1-6, 10), 50 runs/cell (7-9); about 4 minutes
python -m experiments.run_all --runs 20 --sens-runs 10   # quicker
python -m experiments.run_all --only 5 7                 # selected experiments only
python -m visualization.generate_graphs  # figures from the CSV files
python -m experiments.experiment2_stale_history   # a single experiment
```
Outputs: `data/results/*.csv` (`expN_raw.csv` = every run, `expN_summary.csv` = mean/std/95 % CI,
`criterion_D_vs_C.csv`, `exp1_repeatability.csv`, `exp5_analytic_breakeven.csv`, `exp6_trace_seed0.csv`),
`data/results/summary.txt` (human-readable, N/A shown as `N/A`), and figures in `data/results/graphs/`.
In the CSV files a metric that is not applicable (e.g. recovery time when an experiment defines no events) is an EMPTY cell.

## Test
```powershell
python -m pytest -v
```

## The algorithms (all receive the same `ClientView`)
- **A - Fixed Priority:** first available network in a priority list (campus, library, hotspot).
- **B - Strongest RSSI + hysteresis:** switch if a candidate is at least 5 dB stronger.
- **C - QoS baseline, fixed margin:** Q from LIVE probes of the connected link; a handover is considered when
  Q < 0.5; candidates are compared by RSSI only and need a fixed 5 dB margin (our simplification of Chu et al.).
- **D - ConnectWise (proposal):** described below.
- **D0 - ablation (not in the proposal):** same stored history, but no age decay and no confidence margin. It separates
  "using history at all" from "age-decayed confidence", which is the actual claim.
- **D+P - extension (not in the proposal):** D plus persistence: the same candidate must pass the rule in 2 consecutive cycles.

## How Algorithm D works
Stored observation i of candidate c has quality Q_i (same Q score as C) and age a_i = now - t_i (seconds).

```
w_i    = exp(-a_i / tau)                        age-decay weight
n_c    = sum_i w_i                              effective observation count
C_c    = n_c / (n_c + n0)                       confidence (0..1)
Qhat_c = (sum_i w_i*Q_i + n0*Q_prior) / (n_c + n0)    age-decayed estimate
P_sw   = T_int / T_hold                         switching-cost penalty
M_c    = M0 + k*(1 - C_c) + P_sw                confidence-dependent margin
switch from current s to c  only if   Qhat_c - Q_s >= M_c
```
Q_s comes from live probes of the connected network (confidence 1). Disconnected candidates use history only.

| Parameter | Value | Unit / meaning |
|---|---|---|
| tau | 30 | minutes (converted to 1800 s); decay time constant, a 30-min-old observation has weight 0.37 |
| n0 | 1 | observations; strength of the prior |
| k | 0.2 | Q units; extra margin when confidence is 0 |
| M0 | 0.05 | Q units; base hysteresis margin |
| T_hold | 600 | seconds; expected time on the new network |
| T_int | 4 (default) | seconds; interruption per switch. **Our assumption**; Experiment 5 uses 3/30/90 s |
| Q_prior | median of all stored Q, else 0.5 | dimensionless |
| persistence_cycles | 1 | 1 = pure proposal rule; D+P uses 2 |

**Interpretation and assumptions to state in the report (not given in the proposal)**
1. Q_prior is the median of ALL stored Q values (all networks, up to "now"). If only one stale network is stored, the
   prior equals that stale value and the estimate does not move towards a neutral value.
2. Q normalisation, weights, the 0.5 trigger and the 5 dB margin of Algorithm C are our choices (see `qos_baseline.py`).
3. Several candidates pass: the largest surplus (Qhat - Q_s - M_c) wins. Not connected: join the highest Qhat.
4. What the simulated client stores is set by the logging policy (default: one observation per visit); the original Batch 2 stored every probe.
5. With `every_probe`, observations are correlated samples, so n_c grows with sampling rate, not with independent evidence.

## Batch 2b: what changed and why (methodology vs extensions)
Original Algorithm D is unchanged: same equations, global median prior, defaults and code path.

**Methodology changes (not algorithm changes)**
1. **Observation-logging policy** (`simulation/logging_policy.py`). Three kinds of data are kept apart:
   *live measurements* (noisy probes of the connected network, used for the decision on the current network),
   *stored history* (written only by the logger from live probes, plus pre-run seed observations), and
   *ground truth* (true values, used only by the evaluator). Policies: `per_visit` (DEFAULT: one observation per
   network visit, the mean Q of the last 60 s of the visit, stored when the client leaves), `interval` (mean per 300 s
   of connection; partial intervals are discarded), `every_probe` (the original Batch 2 behaviour, kept for comparison).
   Why: storing every probe made the connected network dominate the history and the global median prior (60 of 75
   stored observations in one run) and inflated n_c with correlated probes. `per_visit` was fixed as the default
   before the new results were produced; Experiment 9 compares all three.
2. **Reporting.** Every summary lists exact and tolerance accuracy, poor-connection time, unnecessary switches,
   recovery time, unrecovered events, interruption and probes/hour. Not-applicable values are `N/A` in reports.
   *Exact accuracy*: % of decisions on exactly the ground-truth best network (strict; with two nearly equal networks,
   correctly staying on the second-best counts as a miss). *Tolerance accuracy*: % of decisions whose true Q is within
   0.05 of the best (use it when differences are within noise, e.g. Experiment 3).
3. **Switching-cost grid (Experiment 5)**: T_hold in {300, 600, 1800, 3600} s x T_int in {2, 10, 30, 90} s; 90 s is a
   stress condition. The equation P_sw = T_int/T_hold is unchanged. D's default T_hold stays 600 s everywhere else.
   The scenario-matched reference is T_hold = 1800 s (= simulated session length). Disclosure: the earlier technical
   audit had already shown how T_hold affects D, so no T_hold is presented as tuned; all 16 cells are reported.
4. **Sensitivity experiments**: 7 (tau x k on two stale geometries, mild/severe current network), 8 (prior
   definitions), 9 (logging policy). Alternative priors are clearly labelled and never replace the primary D.
5. The original Batch 2 results are preserved in `data/results_batch2_original/`.

**Extensions (separate classes, reported as extensions)**
- **D-R** (`algorithms/connectwise_reset.py`): before the unchanged D decision, if the live Q of the connected network
  differs from that network's own age-weighted stored mean by more than a threshold (default 0.15, swept 0.05-0.25),
  that network's older observations are forgotten. Tested on a step change, gradual drift, 30 s / 90 s dips and noise (Experiment 10).
- **Alternative priors** (`algorithms/prior_variants.py`): fixed 0.5, per-candidate median, median of network means (sensitivity only).
- D+P (persistence) and D0 (no-decay ablation) are unchanged from Batch 2. D-H (hold-down) was not implemented.

## Simulation results in one place (details: `data/results/summary.txt`; simulated, 100 / 50 runs per cell)
- **Stale history is still a limitation.** With history 2 h or older, D stays on the poor current network in the mild
  geometry (100 % poor time). Logging policy does not change this. In the severe geometry D does switch in part (30.6 % poor at 2 h, dropped world).
- **Prior definition** barely matters for noise and dynamic conditions, but matters in stale cells: in the mild-dropped 2 h
  case D (global median) has 100 % poor time, the per-candidate prior 14 % (it trusts the stale value, i.e. removes the shrinkage under test).
- **tau/k**: with tau = 30 min the original k = 0.2 fails from about 2 h; k = 0 or a longer tau avoids it but removes or weakens the confidence margin. The Experiment 7 grid shows the trade-off.
- **Switching cost**: at the proposal default T_hold = 600 s, D's poor time is 3.5 / 24.5 / 97 / 100 % for T_int 2 / 10 / 30 / 90 s, against C at 0.1 / 0.6 / 1.7 / 5.0 %. With the session-length reference T_hold = 1800 s: 2.4 / 7.0 / 25.4 / 97 %. D is clearly more conservative than C here.
- **Logging policy matters a lot for dynamic conditions**: Experiment 6 D has 33 % poor time and 19 unnecessary switches with `every_probe` but 5.9 % and 2.6 with `per_visit`. The earlier ping-pong was therefore largely a logging artifact. The `interval` policy (300 s) is as bad as `every_probe` (or worse) because visits shorter than the interval store nothing.
- **D-R** removes the step-change ping-pong in this scenario (5.9 % -> 0.4 % poor, 2.7 -> 0 unnecessary), is neutral on dips, slightly worse on gradual drift at small thresholds, and produces false resets under high noise (1.5 per run at 0.05, tolerance accuracy 89.7 % vs 93.9 % for D). The step is much larger than every tested threshold, so the insensitivity to the threshold in that scenario is not evidence of robustness.
- **Success criterion (D beats C: fewer unnecessary switches without more than 10 % extra poor time)**: met in 7 of 42 conditions, but only 3 of 42 are non-vacuous (D actually switched): Experiment 1 scenario 1, and Experiment 3 medium and high noise.

## Metrics (exact definitions are in `simulation/metrics.py`)
poor-connection time (offline time + time on a network whose TRUE Q < 0.5); unnecessary switches (reversed by the next
switch within 300 s, or true gain < 0.05; forced switches excluded); decision accuracy (exact, and within 0.05 Q of the best);
recovery time after an event (censored at the end of the run; N/A if no events); unrecovered events (N/A if no events); switching interruption (s); probes per hour (A and B use none).
Ground truth is used by the evaluator only.

## Known limitations and findings (see summary.txt)
- Simulated numbers only; 30-minute runs, 30 s decision period, three illustrative networks.
- With history older than about 2 hours D almost never switches (confidence is low, margin up to 0.26) and can stay on a poor
  network for the whole run. There is no calibration/exploration yet (the proposal's optional calibration run).
- A sudden drop can be outvoted by a long good history (seen clearly with `every_probe`, much less with `per_visit`): D can bounce
  between two bad networks. Age decay alone does not let the newest evidence override older evidence. Persistence only delays it; D-R is an extension that addresses it.
- D is given the true interruption time T_int (an oracle simplification; a real client must measure it).
- Experiment results depend on the logging policy and on single illustrative scenarios; do not generalise them to real Wi-Fi.
- D is conservative when the true gain is close to its margin, and with large interruption cost (Experiment 5).
- Where D beat C, part of the benefit comes from using stored history at all (compare D0), not only from age decay.
