# CONNECTWISE
## User Manual
**Confidence-Aware Wi-Fi Network Selection Using Age-Decayed Measurement History**

**Course:** EE-353 Computer Networks
**Institution:** National University of Sciences and Technology (NUST)
**Section:** BESE-16A

**Project Team**

| Team Member | CMS ID |
|---|---:|
| Muhammad Zakriya Anjum | 551011 |
| Muhammad Asad Ullah | 576339 |

---

## 1. Introduction

ConnectWise is a Wi-Fi network selection and monitoring system developed to investigate how a device can make better network-selection decisions when it cannot directly measure the quality of every available network.

A device may detect several nearby Wi-Fi networks, but the strongest signal does not necessarily provide the best connection. Network quality also depends on factors such as latency, packet loss, download speed, and upload speed. In practice, a device can directly measure its currently connected network, while information about disconnected networks may only be available from previous observations. These observations can become outdated over time.

ConnectWise addresses this problem through a confidence-aware selection approach. It stores historical network measurements, reduces the influence of older observations, and adjusts its switching requirement according to the confidence associated with a candidate network.

The project consists of two main implementations:

- **Simulation and experimentation:** Evaluates the network-selection algorithms under controlled scenarios, including changing network conditions, noisy measurements, incomplete history, stale observations, and switching costs.
- **Real-world Wi-Fi implementation:** Uses a Windows laptop to scan nearby networks, measure the currently connected network, maintain measurement history, and display a network-selection recommendation through a web dashboard.

The system is designed as a recommendation tool. It does not automatically disconnect from or switch between Wi-Fi networks.

## 2. System Overview

ConnectWise is organized into the following major components:

1. **Network scanning:** Identifies nearby Wi-Fi networks and collects available information such as SSID, signal strength, frequency band, and channel.
2. **Live measurement:** Measures the quality of the currently connected network using latency, packet loss, download speed, and upload speed.
3. **Measurement history:** Stores valid observations in a local SQLite database so that previously visited networks can be evaluated.
4. **Network-selection algorithms:** Applies different selection strategies, including the proposed confidence-aware Algorithm D.
5. **Simulation and experiments:** Evaluates algorithm behaviour using controlled network scenarios and exports results for analysis.
6. **Web dashboard:** Presents the current connection, nearby networks, measurements, recommendations, historical records, and experiment results.

### 2.1 How the System Works

The real-world workflow follows these steps:

1. The application scans the nearby Wi-Fi environment.
2. It identifies the currently connected network.
3. The user requests a measurement of the current connection.
4. The application collects live QoS measurements.
5. A valid observation is stored in the local measurement-history database.
6. The application evaluates the available candidate networks using the information accessible to the client.
7. Algorithm D calculates the estimated quality and switching requirement.
8. The dashboard displays whether the user should stay on the current network or consider switching.

Only the currently connected network can receive direct live end-to-end QoS measurements during a measurement cycle. Disconnected networks are evaluated using available historical evidence and other information visible to the client.

## 3. Software and System Requirements

### 3.1 Hardware Requirements

- A laptop or desktop computer.
- A working Wi-Fi adapter for real-world scanning and measurement.
- An active internet connection for live network measurements.
- Sufficient memory and storage to run Python, the application, and its experiments.

### 3.2 Software Requirements

| Software | Purpose |
|---|---|
| Windows 11 | Primary environment for real-world Wi-Fi functionality |
| Python 3.12 | Project execution and testing environment |
| pip | Python package installation |
| Git | Repository download and version control |
| Web browser | Accessing the ConnectWise dashboard |
| PowerShell | Running setup and application commands |

The simulation and automated tests do not require a physical Wi-Fi connection. The real-world scanning and measurement modules are designed for Windows because they use Windows Wi-Fi command-line utilities.

### 3.3 Python Dependencies

All required Python packages are listed in the project's `requirements.txt` file. Install them using the setup instructions in the next section rather than installing packages individually.

## 4. Installation and Setup

### 4.1 Obtain the Project

Clone the project repository:

```powershell
git clone https://github.com/Zakriya-Anjum/CN_ConnectWise_Project.git
```

Move into the project directory:

```powershell
cd CN_ConnectWise_Project
```

If the repository has already been downloaded, open PowerShell in the existing project directory instead.

### 4.2 Create a Virtual Environment

Create an isolated Python environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4.3 Install Dependencies

Upgrade pip:

```powershell
python -m pip install --upgrade pip
```

Install the project dependencies:

```powershell
python -m pip install -r requirements.txt
```

Wait for the installation to finish before running the application.

### 4.4 Verify the Installation

Check the installed Python version:

```powershell
python --version
```

Verify that the test framework is available:

```powershell
python -m pytest --version
```

The project is now ready to run.

## 5. Running the Web Application

The web dashboard provides the main interface for using the real-world Wi-Fi monitoring and recommendation functionality.

### 5.1 Start the Application

From the project root directory, with the virtual environment activated, run:

```powershell
python -m ui.app
```

The Flask application starts locally.

Open a browser and visit:

```text
http://127.0.0.1:5000
```

Keep the terminal window open while using the dashboard. Closing the terminal or pressing `Ctrl + C` stops the application.

### 5.2 Dashboard Overview

The dashboard provides access to the main monitoring and analysis features.

**Current Connection**

Displays information about the Wi-Fi network to which the device is currently connected.

**Nearby Networks**

Displays the networks detected during scanning. Available information can include network names, signal strength, frequency band, and channel.

**Live Measurement**

Collects current network-quality measurements for the connected network. The measurement process may take approximately a minute, depending on network and speed-test conditions.

**Network Recommendation**

Displays the recommendation produced by the original ConnectWise Algorithm D. The recommendation indicates whether the current connection should be retained or whether a candidate network provides sufficient estimated improvement to justify switching.

**Measurement History**

Displays previously stored measurements. This information allows the application to use historical evidence when evaluating networks that are not currently connected.

**Algorithm Comparison**

Displays the available algorithm-comparison information based on the project's saved experiment results.

**Experiment Results**

Provides access to the simulation experiment results and generated graphs. These results are separate from live measurements of the user's current Wi-Fi connection.

### 5.3 Performing a Network Measurement

To perform a measurement:

1. Start the application and open the dashboard.
2. Confirm that the computer is connected to a Wi-Fi network.
3. Use the network scanning feature to refresh the list of nearby networks.
4. Select the option to measure the currently connected network.
5. Allow the measurement process to complete.
6. Review the displayed measurements and recommendation.
7. Open the measurement-history section to verify that the observation has been recorded.

The measurement process collects the available live QoS information, updates the network history, and evaluates the recommendation.

Only successful and valid measurements are intended to be saved as historical observations. Failed or incomplete measurement attempts should not be treated as valid QoS evidence.

### 5.4 Understanding the Recommendation

The application provides a recommendation rather than performing an automatic handover.

- **Stay:** The candidate network does not provide enough estimated improvement to satisfy the switching requirement.
- **Switch:** A candidate's estimated quality exceeds the current network's quality by at least the calculated switching margin.

A recommendation depends on the available measurements and historical evidence. It should not be interpreted as a guarantee that a candidate network will perform exactly as estimated.

### 5.5 Measurement History

ConnectWise uses SQLite to store historical network observations.

The real-world implementation uses the following local database:

```text
data/real_world_history.sqlite
```

The database is generated locally as the application records measurements. It is intentionally excluded from version control because it contains machine-specific measurement history.

Historical observations are associated with the corresponding network and include the information required by the selection algorithm, such as measured quality and observation time.

The age of an observation is important: older measurements receive less influence when Algorithm D estimates a candidate network's quality.

## 6. Network-Selection Algorithms

The project implements several network-selection strategies for comparison.

All selection algorithms operate using the information available through the client-side `ClientView` abstraction. They do not receive direct access to the simulation's ground-truth network conditions.

### 6.1 Algorithm A — Fixed Priority

This baseline selects a network according to a predefined priority order.

It provides a simple reference strategy and does not evaluate historical QoS evidence or confidence.

### 6.2 Algorithm B — Strongest RSSI with Hysteresis

This strategy uses received signal strength (RSSI) to select a network.

A candidate must be sufficiently stronger than the current network to satisfy the hysteresis requirement. The implementation uses a 5 dB margin to reduce unnecessary switching.

### 6.3 Algorithm C — QoS Baseline

This strategy uses a QoS-based selection approach with a fixed switching condition.

It provides a comparison point for evaluating whether age-decayed historical evidence and confidence-aware switching can improve network-selection decisions.

### 6.4 Algorithm D — Proposed ConnectWise Algorithm

Algorithm D is the main proposed method of the project.

It uses historical QoS observations and reduces the influence of older measurements through exponential age decay. It also adjusts the switching margin according to the confidence associated with the candidate network.

For a candidate network \(c\), the age weight of observation \(i\) is:

\[
w_i=e^{-a_i/\tau}
\]

where:

- \(a_i\) is the age of the observation.
- \(\tau\) is the age-decay time constant.

The total historical evidence is:

\[
n_c=\sum_i w_i
\]

The confidence associated with the candidate is:

\[
C_c=\frac{n_c}{n_c+n_0}
\]

The estimated quality of the candidate is calculated using its age-weighted observations and a prior quality estimate:

\[
\hat Q_c=
\frac{\sum_i w_iQ_i+n_0Q_{\text{prior}}}
{n_c+n_0}
\]

The switching probability cost is represented by:

\[
P_{sw}=\frac{T_{int}}{T_{hold}}
\]

The confidence-dependent switching margin is:

\[
M_c=M_0+k(1-C_c)+P_{sw}
\]

A candidate is considered sufficiently better when:

\[
\hat Q_c-Q_s\geq M_c
\]

where \(Q_s\) is the estimated quality of the currently connected network.

In simple terms, Algorithm D requires stronger evidence before switching to a candidate whose historical measurements are limited or uncertain. As historical observations become older, their influence decreases.

### 6.5 Default Parameters of Algorithm D

The original Algorithm D implementation uses the following default parameters:

| Parameter | Default value | Description |
|---|---:|---|
| \(\tau\) | 30 minutes | Controls how quickly older observations lose influence |
| \(n_0\) | 1 | Controls the influence of the prior estimate |
| \(k\) | 0.2 | Controls the confidence-related part of the switching margin |
| \(M_0\) | 0.05 | Base switching margin |
| \(T_{hold}\) | 600 seconds | Assumed holding period |
| \(T_{int}\) | 4 seconds | Assumed switching interruption |
| \(Q_{prior}\) | 0.5 | Default prior quality estimate |
| Persistence | 1 | Original implementation's default persistence requirement |

These are the defaults of the original proposed Algorithm D. Experimental parameter configurations are evaluated separately and do not automatically replace the original implementation.

### 6.6 Experimental Extensions

Additional algorithm variants were investigated during the project, including D-R, scan-evidence variants, and parameter configurations.

These variants were developed to study possible improvements and limitations under specific experimental conditions. They should be treated as experimental extensions rather than as replacements for the original proposed Algorithm D.

The real-world dashboard uses the original `ConnectWiseAlgorithm` implementation with its default configuration.

## 7. Running the Simulation

The simulation component allows the algorithms to be evaluated under controlled conditions without requiring a physical Wi-Fi network.

The simulation generates network conditions, provides client-visible information to the selection algorithms, and evaluates their decisions against the simulated ground truth.

### 7.1 Run the Main Demonstration

From the project root directory, execute:

```powershell
python main.py
```

This runs the main demonstration of the network-selection algorithms.

To run the baseline demonstration without the proposed Algorithm D:

```powershell
python main.py --baselines-only
```

### 7.2 Run the Experiment Suite

Execute the experiment runner:

```powershell
python -m experiments.run_all
```

This runs the main experiment suite and generates the corresponding result files.

The runner also supports reduced or selected experiment runs where applicable:

```powershell
python -m experiments.run_all --runs 20 --sens-runs 10
```

To run selected experiments:

```powershell
python -m experiments.run_all --only 5 7
```

These options are useful when testing or reproducing a smaller subset of the experiment suite.

### 7.3 Run Individual Experiments

Individual experiment modules can also be executed directly.

For example:

```powershell
python -m experiments.experiment2_stale_history
```

The later experimental studies can be reproduced using:

```powershell
python -m experiments.experiment11_stale_contradiction
python -m experiments.experiment12_parameter_screen
python -m experiments.experiment13_finalist_validation
```

These experiments investigate stale-history contradictions, parameter configurations, and finalist validation.

### 7.4 Generate Experiment Graphs

After the required experiment result files have been generated, run:

```powershell
python -m visualization.generate_graphs
```

The visualization module generates graphs from the available experiment results.

If a graph is missing, first verify that the corresponding experiment has been executed and that its result files are present.

## 8. Understanding Simulation Results

Simulation results are written to the project's data directory.

Important output locations include:

```text
data/
    results/
        CSV result files
        summary files
        graphs/
```

The experiment output files contain information used to compare the algorithms under different simulated conditions.

### 8.1 Raw Results

Raw CSV files contain the individual run-level results generated by an experiment.

They are useful for inspecting individual runs and understanding variation between simulation executions.

### 8.2 Summary Results

Summary CSV files contain aggregated experiment results, such as averages and other statistical summaries.

The human-readable experiment summary is also stored in the results directory when generated by the experiment runner.

### 8.3 Graphs

Generated graphs provide a visual comparison of algorithm performance across the tested scenarios.

They can be used to examine changes in performance, switching behaviour, and the effect of experimental parameters.

### 8.4 Important Interpretation Notes

Simulation results and real-world measurements must be interpreted separately.

The simulation uses illustrative network conditions and controlled scenarios. The real-world implementation collects measurements from actual Wi-Fi networks.

The simulation evaluator may use ground-truth network conditions to calculate performance metrics. However, the selection algorithms receive only the information available through `ClientView`. This separation prevents the algorithms from using information that would not be available to a real client.

A result observed in one simulated scenario should not automatically be generalized to every real-world Wi-Fi environment.

## 9. Running Automated Tests

The project includes an automated test suite covering the algorithms, measurement history, simulation behaviour, experimental extensions, and supporting functionality.

To run the complete test suite:

```powershell
python -m pytest -v
```

For a shorter summary:

```powershell
python -m pytest -q
```

The latest project test run completed with **163 passing tests**.

The tests help verify that the implemented components behave as expected under the conditions covered by the test cases. Passing tests do not guarantee that every real-world network condition will produce an optimal recommendation.

## 10. Troubleshooting

### 10.1 Python Is Not Recognized

If PowerShell does not recognize the `python` command, verify that Python is installed and added to the system PATH.

Try:

```powershell
py --version
```

If the Python launcher is available, it can also be used to create the virtual environment:

```powershell
py -m venv .venv
```

### 10.2 Virtual Environment Activation Is Blocked

If PowerShell reports that script execution is disabled, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 10.3 Module Not Found

If Python reports that a module is missing, make sure the virtual environment is activated and install the dependencies again:

```powershell
python -m pip install -r requirements.txt
```

Also verify that commands are being executed from the project root directory.

### 10.4 Dashboard Does Not Open

If the browser cannot access the dashboard:

1. Confirm that the application was started using `python -m ui.app`.
2. Check the terminal for startup errors.
3. Confirm that the browser address is `http://127.0.0.1:5000`.
4. Keep the terminal running while accessing the dashboard.
5. If the configured port is already in use, resolve the port conflict before restarting the application.

### 10.5 Wi-Fi Networks Are Not Detected

The real-world scanning feature requires Windows and an active Wi-Fi adapter.

Check that:

- Wi-Fi is enabled.
- The adapter is functioning.
- The computer is within range of available networks.
- Windows can detect nearby wireless networks.

### 10.6 Live Measurement Fails

Live measurement may fail because of network connectivity, unavailable measurement services, firewall restrictions, or temporary external service problems.

Check the internet connection and retry the measurement.

Speed-test results may vary depending on the selected server and network congestion. ICMP ping results may also be affected by network policies.

### 10.7 Measurement History Is Empty

Historical recommendations depend on previously stored observations.

If the database does not contain measurements for a candidate network, the original Algorithm D can still evaluate the candidate using its prior estimate, but the available historical evidence and confidence will be limited.

Connect to the network and perform a successful measurement to build its history.

### 10.8 Experiment Results or Graphs Are Missing

Some experiment results and graphs are generated only after their corresponding experiment modules have been executed.

Run the required experiment first, then generate the graphs:

```powershell
python -m experiments.run_all
python -m visualization.generate_graphs
```

For experiments 11–13, execute the corresponding individual experiment commands in Section 7.3.

## 11. Limitations and Considerations

The following limitations should be considered when using ConnectWise:

1. **Historical evidence:** Measurements for disconnected networks may be outdated or incomplete.
2. **Measurement variability:** Latency, packet loss, and speed-test results can vary due to external network conditions.
3. **Wi-Fi scanning:** The information available from Windows scanning depends on the wireless adapter and the information reported by nearby access points.
4. **Sequential measurements:** Candidate networks are not all measured simultaneously. Their conditions may change between observations.
5. **Simulation assumptions:** Simulated network conditions represent controlled scenarios and may not capture every real-world situation.
6. **Recommendation-only operation:** The application does not automatically switch the device between Wi-Fi networks.
7. **Hardware and operating-system dependency:** Real-world scanning and measurement functionality is designed around the Windows environment.

The recommendation should therefore be treated as decision support rather than a guarantee of future network performance.

## 12. Conclusion

ConnectWise provides a framework for evaluating Wi-Fi network-selection decisions when direct measurements are not available for every candidate network.

The project combines network scanning, live QoS measurement, historical measurement storage, confidence-aware selection, simulation experiments, and a web-based monitoring interface.

The proposed Algorithm D uses age-decayed historical observations and a confidence-dependent switching margin to account for uncertainty when evaluating candidate networks. The simulation framework supports controlled evaluation of this approach, while the real-world implementation demonstrates the measurement and recommendation workflow using a Windows laptop.

Together, these components provide a working implementation and an experimental foundation for further investigation of confidence-aware Wi-Fi network selection.
