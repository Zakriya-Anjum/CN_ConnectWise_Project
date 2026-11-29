# ConnectWise
**Confidence-Aware Wi-Fi Network Selection Using Age-Decayed Measurement History**
EE-353 Computer Networks, NUST (BESE-16A) - Muhammad Zakriya Anjum, Muhammad Asad Ullah

## Overview
A laptop often sees several Wi-Fi networks (campus, library, phone hotspot). The strongest RSSI is not
always the best connection, a client can only measure the network it is connected to, stored measurements
of other networks grow stale, and switching interrupts connectivity. ConnectWise improves the QoS-aware
handover rule of Chu et al. (Sensors, 2023) by trusting old measurements less and widening the switching
margin when confidence is low.

## Current status (Batch 1)
- [x] Validated network data model and scenario generator (2 predefined scenarios, seeded)
- [x] Algorithm A - Fixed Priority
- [x] Algorithm B - Strongest RSSI with Hysteresis
- [x] Algorithm C - QoS baseline with fixed margin
- [x] Scenario runner, terminal comparison, unit tests
- [ ] Algorithm D (age-decayed confidence) - Batch 2
- [ ] Experiments 1-2, CSV export, graphs - Batch 3

## Folder structure
```
ConnectWise/
  algorithms/   common.py  fixed_priority.py  rssi_hysteresis.py  qos_baseline.py
  simulation/   network_generator.py  scenario_runner.py
  experiments/  (experiments added in Batch 3)
  data/results/ (CSV output, Batch 3)
  tests/        test_baselines.py
  main.py  requirements.txt  README.md  .gitignore
```
`algorithms/common.py` is an addition to the planned structure: it holds the shared data model
(`Network`, `ClientView`, `Decision`) so all algorithms use identical inputs/outputs.

## Setup (Windows 11, PowerShell, from the project folder)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```
If activation is blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.

## Run
```powershell
python main.py                          # both scenarios
python main.py --scenario 2             # one scenario
python main.py --seed 7 --jitter 0.05   # seeded random variation of values
```

## Test
```powershell
python -m pytest -v
```

## Information boundary
Algorithms receive only a `ClientView`: scan results (RSSI, availability of every network) and live
probe results of the CURRENT network. True QoS values of other networks are ground truth, used only by the
evaluator in `scenario_runner.py`.

## The algorithms
**A - Fixed Priority.** Picks the first available network in a priority list (default campus, library,
hotspot). Ignores RSSI and QoS. Networks not in the list are never chosen.

**B - Strongest RSSI + Hysteresis.** Picks the strongest available network, but switches only if
`candidate_rssi - current_rssi >= 5 dB` (default). Example: -60 to -52 dBm = 8 dB, switch; -60 to -58 = 2 dB, stay.

**C - QoS baseline, fixed margin.** `Q = w_TP*TP_s + w_PL*PL_s + w_AT*AT_s + w_RSSI*RSSI_s`, latency in place
of application priority, all terms in [0,1], higher always better.

Our assumptions (NOT values from Chu et al.; to be stated as such in the report):
1. Linear normalisation with fixed caps: throughput 0-100 Mbps, loss 0-10 % (inverted), latency 0-200 ms
   (inverted), RSSI -90 to -30 dBm.
2. Weights: throughput 0.35, loss 0.25, latency 0.20, RSSI 0.20.
3. Q is computed from live probes of the connected network only; disconnected candidates are compared by RSSI only.
4. A handover is considered only when `Q_current < 0.5`.
5. When triggered, the strongest-RSSI candidate is chosen and we switch only if it is at least 5 dB stronger
   (a constant margin, independent of data age).

## Known limitations
- Simulation values are illustrative, not NUST measurements.
- Algorithm C's trigger threshold and dB margin are our simplifications of the paper's OHA/OHAQR.
- No stored history yet, and no real Wi-Fi switching.

## Next step: Algorithm D
Store timestamped observations per candidate, apply `w_i = exp(-a_i/tau)`, compute confidence and the
age-decayed estimate, and switch only if `Q_hat_c - Q_s >= M_0 + k(1 - C_c) + T_int/T_hold`.
