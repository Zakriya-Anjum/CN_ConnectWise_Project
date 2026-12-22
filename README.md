
# ConnectWise
**Confidence-Aware Wi-Fi Network Selection Using Age-Decayed Measurement History**

EE-353 Computer Networks, NUST (BESE-16A)
Muhammad Zakriya Anjum, Muhammad Asad Ullah

## Overview

A laptop often sees several Wi-Fi networks, such as campus networks, libraries, and phone hotspots. However, the strongest RSSI does not necessarily indicate the best connection. A client can directly measure only its currently connected network, measurements of disconnected networks become stale, and switching networks interrupts connectivity.

ConnectWise explores a confidence-aware Wi-Fi selection approach that uses stored QoS measurements of previously visited networks. Older observations receive lower weights, and the switching margin increases when confidence in a candidate network is low.

The proposed Algorithm D builds on QoS-aware handover logic. Its contribution is the use of age-decayed historical evidence and a confidence-dependent switching margin. We do not claim that multi-attribute scoring or measurement history are new.

**Important distinction:** Simulation experiments use illustrative network conditions. Real-world measurements are collected separately using a Windows laptop and are reported as a small pilot validation, not as a controlled performance comparison.

## Project Status

- [x] Batch 1: data model, scenarios, Algorithms A, B, C, runner, 28 tests.
- [x] Batch 2: measurement history, Algorithm D, time-based simulator, six experiments, CSVs, graphs, 81 tests.
- [x] Batch 2b: logging policy, N/A-aware reporting, sensitivity experiments, D-R extension study, 106 tests.
- [x] Real-world Windows Wi-Fi measurement and recommendation pipeline.
- [x] D+Evidence and D+Evidence+Freshness experimental extensions.
- [x] Real-world pilot on NUST Central Library and eduroam.
- [x] Automated test suite: 119 tests passing.
- [ ] Final conference-style report and demonstration video.
- [ ] Final presentation and evaluation.

## Folder Structure

```text
algorithms/
    common.py
    fixed_priority.py
    rssi_hysteresis.py
    qos_baseline.py
    history.py
    connectwise.py
    connectwise_reset.py
    prior_variants.py
    connectwise_evidence.py
    connectwise_freshness.py

simulation/
    network_generator.py
    scenario_runner.py
    timeline.py
    metrics.py
    experiment_scenarios.py
    logging_policy.py

experiments/
    common.py
    cases.py
    experiment1..10_*.py
    run_all.py

real_world/
    windows_wifi.py
    live_measurements.py
    monitor.py
    recommend.py
    connectwise_service.py

visualization/
    generate_graphs.py

data/
    results/


tests/
    test_baselines.py
    test_history.py
    test_connectwise.py
    test_simulation.py
    test_logging_policy.py
    test_extensions_and_reporting.py
    test_connectwise_evidence.py
    test_connectwise_freshness.py

main.py
requirements.txt
README.md
.gitignore
```

The real-world SQLite measurement database is generated locally and is intentionally excluded from version control.

## Setup (Windows 11, PowerShell)

Run these commands from the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

The real-world measurement functionality uses Windows Wi-Fi command-line utilities, Windows ping, and speedtest-cli. Therefore, the real-world modules are intended for Windows.

## Running the Project

### Simulation

```powershell
python main.py
python main.py --baselines-only
python -m experiments.run_all
python -m experiments.run_all --runs 20 --sens-runs 10
python -m experiments.run_all --only 5 7
python -m visualization.generate_graphs
python -m experiments.experiment2_stale_history
```

The simulation compares Algorithms A, B, C, and D under predefined scenarios.

The experiment runner executes ten experiments. The default experiment configuration uses 100 runs per cell for experiments 1–6 and 10, and 50 runs per cell for experiments 7–9.

Outputs are saved under:

- `data/results/` — current simulation CSV files and summary.
- `data/results/graphs/` — generated figures.


### Real-World Measurement

Collect one measurement from the currently connected Wi-Fi:

```powershell
python -m real_world.monitor
```

Run the original ConnectWise recommendation:

```powershell
python -m real_world.recommend
```

Compare all three real-world algorithm variants:

```powershell
python -m real_world.connectwise_service
```

The comparison runs:

1. Original Algorithm D.
2. D+Evidence.
3. D+Evidence+Freshness.

The service displays candidate estimates, confidence, gain, switching margin, and the final recommendation.

**Automatic Wi-Fi switching is disabled.** The system provides recommendations only.

## Web UI

From the project folder:

```powershell
python -m pip install -r requirements.txt
python -m ui.app
```

Open http://127.0.0.1:5000 and keep the terminal open. Press Ctrl+C to stop.

Scanning and measuring need Windows with Wi-Fi turned on. "Scan networks" lists what is nearby, "Measure this network" tests the connected network (about a minute) and shows the stay or switch decision. The comparison table and experiment graphs show saved simulation results, not your Wi-Fi.

### Stay or switch decision

![Stay or switch decision](docs/images/decision.png)

### Measurement history

![Measurement history](docs/images/history.png)

### Algorithm comparison

![Algorithm comparison](docs/images/comparison.png)

### Experiment graphs

![Experiment graphs](docs/images/experiments.png)

## Algorithms

All selection algorithms receive the same `ClientView` abstraction.

- **A — Fixed Priority:** Selects the first available network in a predefined priority list.
- **B — Strongest RSSI with Hysteresis:** Switches when a candidate is at least 5 dB stronger.
- **C — QoS Baseline:** Uses live QoS measurements of the connected network and a fixed switching condition. Candidate selection uses RSSI and a 5 dB margin.
- **D — ConnectWise:** The proposed confidence-aware algorithm using age-decayed historical measurements.
- **D0 — Ablation:** Uses stored history without age decay and the confidence margin.
- **D+P — Persistence Extension:** Requires a candidate to pass the switching rule in two consecutive cycles.
- **D-R — Reset Extension:** Resets old observations when current live QoS differs substantially from the network's historical estimate.
- **D+Evidence — Evidence Extension:** Requires at least one historical observation for a disconnected candidate before it can be recommended.
- **D+Evidence+Freshness — Freshness Extension:** Adds a maximum age of 30 minutes for the newest candidate observation.

The two real-world extensions are separate from the original proposed Algorithm D. They do not replace or modify its equations or default parameters.

## How Algorithm D Works

For each stored observation of candidate network c:

```text
w_i    = exp(-a_i / tau)
n_c    = sum_i w_i
C_c    = n_c / (n_c + n0)
Qhat_c = (sum_i w_i * Q_i + n0 * Q_prior) / (n_c + n0)

P_sw   = T_int / T_hold
M_c    = M0 + k * (1 - C_c) + P_sw
```

A switch from the currently connected network s to candidate c is recommended only when:

```text
Qhat_c - Q_s >= M_c
```

Where:

- `a_i` is the age of an observation.
- `w_i` is its age-decay weight.
- `n_c` is the effective observation count.
- `C_c` is confidence in the candidate's historical evidence.
- `Qhat_c` is the estimated candidate QoS.
- `Q_s` is the live QoS of the currently connected network.
- `M_c` is the confidence-dependent switching margin.

The original parameters are:

| Parameter | Value |
|---|---|
| tau | 30 minutes |
| n0 | 1 |
| k | 0.2 |
| M0 | 0.05 |
| T_hold | 600 seconds |
| T_int | 4 seconds (assumption) |
| Q_prior | Median of stored QoS values, or 0.5 if none |
| persistence_cycles | 1 |

The original equations and parameters remain unchanged in the real-world implementation.

## Real-World Implementation

The real-world implementation uses a Windows laptop to collect information from nearby Wi-Fi networks and measure the currently connected network.

### Wi-Fi Scanning

`real_world/windows_wifi.py` uses Windows `netsh` commands to collect:

- SSID and BSSID information.
- Signal strength.
- Frequency band and channel, where available.
- Access-point station and channel-utilization information, where reported.
- Currently connected network information.

The scanner aggregates access points by SSID and selects the strongest visible BSSID for each SSID.

For disconnected networks, signal strength may be estimated from the Windows signal percentage. This is not treated as a direct QoS measurement.

### Live QoS Measurement

`real_world/live_measurements.py` collects measurements for the currently connected network:

- Latency and packet loss using ICMP ping.
- Download throughput using speedtest-cli.
- Upload throughput using speedtest-cli.

The measured values are used to calculate the QoS score and save a historical observation.

Speed-test results can vary due to the selected server, internet congestion, and other external conditions. ICMP traffic can also be deprioritized by networks.

### Measurement History

`algorithms/history.py` stores historical observations using SQLite.

The real-world service uses:

```text
data/real_world_history.sqlite
```

This database is local to the machine and is excluded from Git.

Only the currently connected network receives direct live QoS measurements. Disconnected candidates are evaluated using stored historical evidence.

### Experimental Extensions

D+Evidence rejects disconnected candidates with no historical observations.

D+Evidence+Freshness additionally rejects candidates whose newest observation is older than 30 minutes.

These extensions introduce eligibility conditions while retaining the original Algorithm D switching-margin calculation.

### Safety

The implementation is recommendation-only. It does not automatically disconnect or switch Wi-Fi networks.

## Real-World Pilot Validation

A small pilot was conducted using two networks:

- NUST Central Library.
- eduroam.

Measurements were collected sequentially while connected to each network. The connected network was measured live, while alternative networks were evaluated using previously stored observations.

In the tested runs, the original D, D+Evidence, and D+Evidence+Freshness variants all recommended staying on the currently connected network.

The pilot demonstrates that the Windows scanning, measurement, history, and recommendation pipeline works with real Wi-Fi networks.

It does **not** establish that one algorithm outperforms another. The tests were not simultaneous or controlled experiments, and network conditions changed between measurements.

## Simulation Results

Simulation results are separate from the real-world pilot.

Important findings include:

- Stale history remains a limitation. In the mild stale-history scenario, D can remain on a poor network for the entire run when history is two hours old or older.
- Prior definition has little effect in some noise and dynamic scenarios but can significantly affect stale-history results.
- Switching-cost parameters strongly affect D's willingness to switch.
- Logging policy substantially affects dynamic-condition results.
- D-R can reduce ping-pong in the tested step-change scenario but may produce false resets under high noise.
- The success criterion comparing D with C was met in 7 of 42 conditions, but only 3 were non-vacuous cases in which D actually switched.

These results should be interpreted within the tested simulation scenarios and should not be generalized to all real Wi-Fi environments.

Detailed results are available in `data/results/summary.txt`.

## Metrics

The simulation evaluates:

- Poor-connection time.
- Unnecessary switches.
- Exact decision accuracy.
- Tolerance accuracy.
- Recovery time.
- Unrecovered events.
- Switching interruption.
- Probes per hour.

Ground-truth network conditions are used by the simulation evaluator only. The selection algorithms receive the information available through `ClientView`.

## Testing

Run the automated test suite:

```powershell
python -m pytest -v
```

The current local test suite contains 119 passing tests, covering the baseline algorithms, history, simulation, original ConnectWise implementation, and experimental extensions.

## Limitations

- The simulation uses illustrative networks and predefined scenarios.
- The real-world pilot is small and is not a controlled comparative evaluation.
- Only the currently connected network can be measured directly.
- Disconnected networks depend on historical measurements.
- Scan RSSI for disconnected networks may be estimated from signal percentage.
- Multiple access points sharing an SSID are aggregated at the SSID level.
- Speed-test results depend on external internet conditions and the selected test server.
- The interruption time is assumed in the original algorithm rather than dynamically learned.
- A 30-minute freshness cutoff in D+Evidence+Freshness is an experimental design choice, not a validated universal threshold.
- Automatic network switching is not implemented.

## Research Scope

ConnectWise investigates whether age-decayed historical evidence and confidence-dependent switching margins can make Wi-Fi network selection more cautious when candidate information is incomplete or stale.

The simulation provides repeatable experiments, while the real-world pilot demonstrates the feasibility of collecting measurements and producing recommendations on an actual Windows laptop.

Further controlled testing across more networks, locations, and time periods is required before making broad performance claims.
