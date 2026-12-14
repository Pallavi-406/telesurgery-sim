# 5G Tele-Surgery Mission Control — Network & Latency Simulator

An interactive discrete-event simulation dashboard built with **Python, SimPy, NetworkX, Plotly, and Streamlit** that models remote robotic surgery traffic over a 5G + core fiber network and evaluates clinical safety limits in real time.

🔗 **Live Demo:** [Launch 5G Tele-Surgery Mission Control](https://dbnp5ifct3vp4e5lxbwdfl.streamlit.app/)

---

## Overview

Remote robotic surgery requires ultra-reliable, low-latency communication (5G URLLC). Even brief congestion bursts or jitter spikes can destabilize haptic force feedback and force an emergency robotic lock.

This simulator models a multi-hop path from a **Surgeon Console** to a **Remote Surgical Robot** across configurable city-to-city distances, comparing **5G URLLC Network Slicing** against shared best-effort networks, with **autonomous failover** to a backup fiber backbone and a **Monte Carlo distance sweep** for statistical benchmarking.

---

## Key Features

* **Multi-Stream QoS Modeling:** Simulates three concurrent surgical traffic streams with distinct latency and stability budgets:
  * **Robotic Control Commands (P1 — URLLC):** Target RTT ≤ 100 ms
  * **Haptic Force Feedback (P2 — URLLC):** Target Jitter ≤ 10 ms
  * **4K Stereoscopic Video (P3 — eMBB):** Target RTT ≤ 150 ms
* **Realistic Network Impairments:**
  * Fiber propagation delay (~5 µs/km one-way)
  * M/M/1 priority queueing delay under configurable background congestion
  * **Gilbert-Elliott two-state Markov chain** (`GOOD` / `BAD`) for burst packet loss
* **Autonomous Failover Routing:** Dynamically switches traffic from the Primary Fiber Backbone to a Backup Failover Fiber route (+120 km detour, lower congestion) during sustained degradation and restores primary routing once stabilized.
* **Clinical Safety Engine:** Evaluates every packet against published tele-surgery thresholds and triggers a simulated **Emergency Clutch Lock** when RTT > 200 ms, haptic jitter > 25 ms, or consecutive packet drops ≥ 3.
* **Monte Carlo Distance Sweep (50 km – 2000 km):** Runs multi-seed statistical sweeps comparing **5G URLLC Slicing (ON)** vs. **Standard 5G (OFF)** across nine distance intervals, plotting Safe Operating Envelope (%) and Mean Control RTT (ms) against clinical thresholds.
* **Mission Control NOC Dashboard:** Features a live SVG primary/failover topology diagram, stacked RTT & jitter waveforms, 3 radial QoS health gauges, a color-coded safety event log, and one-click **Telemetry CSV export**.

---

## Project Architecture

```text
telesurgery-sim/
├── .streamlit/
│   └── config.toml        # Dark NOC theme configuration
├── src/
│   ├── __init__.py
│   ├── config.py          # Simulation parameters & clinical safety thresholds
│   ├── channel.py         # NetworkX dual topology, M/M/1 queueing, Gilbert-Elliott model
│   └── simulator.py       # SimPy discrete-event engine, failover, safety & Monte Carlo sweep
├── app.py                 # Streamlit Mission Control dashboard & Monte Carlo analytics
├── requirements.txt
└── README.md
