import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from src.config import SafetyThresholds, SimulationConfig
from src.simulator import run_monte_carlo_sweep, run_simulation

st.set_page_config(
    page_title="5G Mission Control — Tele-Surgery Simulator",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- Mission Control NOC Styling ---
st.markdown(
    """
    <style>
      .block-container { padding-top: 3.5rem; padding-bottom: 1.5rem; }
      .noc-header {
        display: flex; justify-content: space-between; align-items: center;
        background: linear-gradient(90deg, #0b1222 0%, #111c33 100%);
        border: 1px solid #1e293b; border-radius: 10px;
        padding: 14px 20px; margin-bottom: 12px;
      }
      .noc-title { font-size: 1.25rem; font-weight: 700; letter-spacing: 0.05em; color: #f8fafc; margin: 0; }
      .noc-sub { font-size: 0.82rem; color: #94a3b8; margin-top: 2px; }
      .status-pill {
        padding: 6px 14px; border-radius: 999px; font-weight: 700;
        font-size: 0.8rem; letter-spacing: 0.08em; font-family: monospace;
      }
      .pill-safe { background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid #10b981; }
      .pill-warn { background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid #f59e0b; }
      .pill-halt { background: rgba(239,68,68,0.18); color: #f87171; border: 1px solid #ef4444; }
      .route-card {
        background: #0b1222; border: 1px solid #1e293b;
        border-radius: 10px; padding: 14px 18px; margin-bottom: 14px;
      }
      .log-box {
        background: #070b14; border: 1px solid #1e293b; border-radius: 10px;
        padding: 10px 14px; max-height: 230px; overflow-y: auto;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.82rem;
      }
      .log-row {
        display: grid; grid-template-columns: 70px 95px 90px 1fr; gap: 10px;
        padding: 6px 0; border-bottom: 1px solid #111c33; align-items: center;
      }
      .log-row:last-child { border-bottom: none; }
      .badge {
        display: inline-block; padding: 2px 8px; border-radius: 4px;
        font-weight: 700; font-size: 0.72rem; text-align: center;
      }
      .b-INFO { background: rgba(56,189,248,0.15); color: #38bdf8; }
      .b-FAILOVER { background: rgba(245,158,11,0.18); color: #fbbf24; }
      .b-RECOVERY { background: rgba(16,185,129,0.18); color: #34d399; }
      .b-HALT { background: rgba(239,68,68,0.2); color: #f87171; }
      div[data-testid="stMetric"] {
        background: #0b1222; border: 1px solid #1e293b;
        border-radius: 8px; padding: 10px 14px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def cached_run(
    distance_km: float,
    congestion: float,
    slicing: bool,
    failover: bool,
    duration: float,
    seed: int,
):
    cfg = SimulationConfig(
        distance_km=distance_km,
        congestion_load=congestion,
        slicing_enabled=slicing,
        failover_enabled=failover,
        duration_sec=duration,
        seed=seed,
    )
    return run_simulation(cfg, SafetyThresholds())


@st.cache_data(show_spinner=False)
def cached_monte_carlo(congestion: float, failover: bool, trials: int):
    return run_monte_carlo_sweep(
        congestion_load=congestion,
        failover_enabled=failover,
        trials_per_point=trials,
    )


def make_gauge(title: str, value: float, subtitle: str) -> go.Figure:
    color = "#10b981" if value >= 95 else ("#f59e0b" if value >= 80 else "#ef4444")
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value,
            domain={"x": [0, 1], "y": [0, 0.70]},
            number={"suffix": "%", "font": {"size": 24, "color": "#f8fafc"}},
            title={
                "text": f"<b>{title}</b><br><span style='font-size:11px;color:#94a3b8'>{subtitle}</span>",
                "font": {"size": 13, "color": "#e2e8f0"},
            },
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#475569"},
                "bar": {"color": color, "thickness": 0.32},
                "bgcolor": "#0f172a",
                "borderwidth": 1,
                "bordercolor": "#1e293b",
                "steps": [
                    {"range": [0, 80], "color": "rgba(239,68,68,0.12)"},
                    {"range": [80, 95], "color": "rgba(245,158,11,0.12)"},
                    {"range": [95, 100], "color": "rgba(16,185,129,0.12)"},
                ],
            },
        )
    )
    fig.update_layout(
        paper_bgcolor="#0b1222",
        font={"color": "#e2e8f0"},
        height=195,
        margin=dict(l=20, r=20, t=55, b=12),
    )
    return fig


def render_route_svg(distance_km: float, backup_pct: float, failovers: int, halts: int) -> str:
    primary_color = "#ef4444" if halts > 0 else ("#f59e0b" if failovers > 0 else "#38bdf8")
    backup_color = "#10b981" if failovers > 0 else "#64748b"
    backup_dash = "0" if failovers > 0 else "6,6"
    status_label = (
        f"BACKUP ACTIVE ({backup_pct:.1f}% traffic rerouted)"
        if failovers > 0
        else "PRIMARY FIBER NOMINAL"
    )
    html = f"""
    <div class="route-card">
      <div style="display:flex;justify-content:space-between;margin-bottom:6px;font-size:0.78rem;color:#94a3b8;font-family:monospace;">
        <span>MULTI-HOP 5G + CORE FIBER TOPOLOGY ({distance_km:.0f} KM)</span>
        <span style="color:{backup_color if failovers > 0 else primary_color};font-weight:700;">{status_label}</span>
      </div>
      <svg viewBox="0 0 1000 135" width="100%" height="120" xmlns="http://www.w3.org/2000/svg">
        <line x1="95" y1="68" x2="215" y2="68" stroke="#38bdf8" stroke-width="3"/>
        <line x1="215" y1="68" x2="345" y2="68" stroke="#38bdf8" stroke-width="3"/>
        <line x1="655" y1="68" x2="785" y2="68" stroke="#38bdf8" stroke-width="3"/>
        <line x1="785" y1="68" x2="905" y2="68" stroke="#38bdf8" stroke-width="3"/>
        <path d="M 345 68 Q 500 15 655 68" fill="none" stroke="{primary_color}" stroke-width="3.5"/>
        <text x="500" y="24" fill="{primary_color}" font-size="11" font-family="monospace" text-anchor="middle">
          PRIMARY FIBER ({distance_km:.0f} km)
        </text>
        <path d="M 345 68 Q 500 122 655 68" fill="none" stroke="{backup_color}" stroke-width="3" stroke-dasharray="{backup_dash}"/>
        <text x="500" y="124" fill="{backup_color}" font-size="11" font-family="monospace" text-anchor="middle">
          FAILOVER FIBER (+120 km) — {failovers} switch(es)
        </text>
        <g font-family="sans-serif" font-size="11" text-anchor="middle" fill="#f8fafc">
          <rect x="25" y="48" width="110" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="80" y="72">Surgeon Console</text>
          <rect x="170" y="48" width="100" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="220" y="72">5G gNodeB (A)</text>
          <rect x="300" y="48" width="90" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="345" y="72">Edge MEC</text>
          <rect x="610" y="48" width="90" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="655" y="72">Remote MEC</text>
          <rect x="730" y="48" width="100" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="780" y="72">5G gNodeB (B)</text>
          <rect x="860" y="48" width="115" height="40" rx="8" fill="#0f172a" stroke="{primary_color}" stroke-width="1.8"/>
          <text x="917" y="72">Surgical Robot</text>
        </g>
      </svg>
    </div>
    """
    return "\n".join(line.strip() for line in html.splitlines() if line.strip())


def render_event_log(events: list[dict[str, str]]) -> str:
    rows = []
    for e in events:
        sev = e["Severity"]
        rows.append(
            f'<div class="log-row">'
            f'<span style="color:#64748b;">{e["Time (s)"]}s</span>'
            f'<span class="badge b-{sev}">{sev}</span>'
            f'<span style="color:#94a3b8;">{e["Route"]}</span>'
            f'<span style="color:#e2e8f0;">{e["Event"]}</span>'
            f'</div>'
        )
    return f'<div class="log-box">{"".join(rows)}</div>'


# --- Placeholder for Top NOC Header (filled after simulation runs) ---
header_slot = st.empty()

# --- Horizontal NOC Command Bar ---
with st.container(border=True):
    bar = st.columns([2.2, 2.2, 1.3, 1.3, 1.1, 0.9])
    with bar[0]:
        distance_km = st.slider("Distance (km)", 50, 2000, 500, step=50)
    with bar[1]:
        congestion = st.slider("Network Congestion", 0.10, 0.95, 0.70, step=0.05)
    with bar[2]:
        slicing_enabled = st.toggle("5G URLLC Slice", value=True)
    with bar[3]:
        failover_enabled = st.toggle("Auto-Failover", value=True)
    with bar[4]:
        duration_sec = st.selectbox("Window (s)", [5, 10, 20, 30], index=1)
    with bar[5]:
        seed = st.number_input("Seed", min_value=1, max_value=9999, value=42)

thresholds = SafetyThresholds()
df, summary, events = cached_run(
    float(distance_km),
    float(congestion),
    bool(slicing_enabled),
    bool(failover_enabled),
    float(duration_sec),
    int(seed),
)

# --- Fill Top NOC Status Header ---
if summary["emergency_halts"] == 0 and summary["safe_pct"] >= 97.0:
    pill_cls, pill_text = "pill-safe", "● LINK NOMINAL — SAFE TO OPERATE"
elif summary["emergency_halts"] == 0:
    pill_cls, pill_text = "pill-warn", "▲ DEGRADED — SURGEON CAUTION"
else:
    pill_cls, pill_text = "pill-halt", f"■ CLUTCH LOCK ({summary['emergency_halts']} HALTS)"

header_slot.markdown(
    f"""
    <div class="noc-header">
      <div>
        <div class="noc-title">5G TELE-SURGERY MISSION CONTROL</div>
        <div class="noc-sub">Real-time URLLC Network Slicing, Multi-Stream QoS & Autonomous Failover Telemetry</div>
      </div>
      <div class="status-pill {pill_cls}">{pill_text}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- KPI Strip ---
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Safe Envelope", f"{summary['safe_pct']:.1f}%")
k2.metric("Mean Control RTT", f"{summary['mean_rtt_ms']:.1f} ms")
k3.metric("P95 RTT", f"{summary['p95_rtt_ms']:.1f} ms")
k4.metric("Packet Loss", f"{summary['packet_loss_pct']:.2f}%")
k5.metric("Failover Switches", str(summary["failover_count"]))
k6.metric("Emergency Halts", str(summary["emergency_halts"]))

# --- Primary + Failover Fiber Route Diagram ---
st.markdown(
    render_route_svg(
        distance_km,
        summary["backup_usage_pct"],
        summary["failover_count"],
        summary["emergency_halts"],
    ),
    unsafe_allow_html=True,
)

# --- Main Mission Control Grid: Left Stacked Waveforms | Right 3 Radial QoS Gauges ---
left_col, right_col = st.columns([2.2, 1.0])

with left_col:
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        row_heights=[0.56, 0.44],
        subplot_titles=(
            "End-to-End Round-Trip Latency (Control vs. 4K Video)",
            "Haptic & Control Jitter Monitor",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=df["time_sec"],
            y=df["video_rtt_ms"],
            name="4K Video RTT",
            line=dict(color="rgba(168,85,247,0.55)", width=1.2),
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["time_sec"],
            y=df["control_rtt_ms"],
            name="Control RTT (P1)",
            line=dict(color="#38bdf8", width=1.8),
        ),
        row=1,
        col=1,
    )

    halts = df[df["safety_state"] == "EMERGENCY_HALT"]
    if not halts.empty:
        fig.add_trace(
            go.Scatter(
                x=halts["time_sec"],
                y=halts["control_rtt_ms"].fillna(thresholds.halt_rtt_ms),
                mode="markers",
                name="Clutch Lock Halt",
                marker=dict(color="#ef4444", size=7, symbol="x"),
            ),
            row=1,
            col=1,
        )

    fig.add_hline(y=thresholds.safe_rtt_ms, line_dash="dash", line_color="#f59e0b", row=1, col=1)
    fig.add_hline(y=thresholds.halt_rtt_ms, line_dash="dash", line_color="#ef4444", row=1, col=1)

    fig.add_trace(
        go.Scatter(
            x=df["time_sec"],
            y=df["haptic_jitter_ms"],
            name="Haptic Jitter (P2)",
            line=dict(color="#10b981", width=1.5),
            fill="tozeroy",
            fillcolor="rgba(16,185,129,0.10)",
        ),
        row=2,
        col=1,
    )
    fig.add_hline(y=thresholds.safe_jitter_ms, line_dash="dash", line_color="#f59e0b", row=2, col=1)

    fig.update_layout(
        paper_bgcolor="#0b1222",
        plot_bgcolor="#070b14",
        font=dict(color="#cbd5e1", size=11),
        height=615,
        margin=dict(l=45, r=20, t=75, b=35),
        legend=dict(orientation="h", yanchor="bottom", y=1.07, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor="#1e293b", title_text="Simulation Time (s)", row=2, col=1)
    fig.update_yaxes(gridcolor="#1e293b", title_text="ms", row=1, col=1)
    fig.update_yaxes(gridcolor="#1e293b", title_text="ms", row=2, col=1)

    st.plotly_chart(fig, width="stretch", theme=None)

with right_col:
    st.plotly_chart(
        make_gauge("Robotic Control (P1)", summary["control_health"], f"Avg {summary['mean_rtt_ms']:.1f} ms | Target ≤100ms"),
        width="stretch",
        theme=None,
    )
    st.plotly_chart(
        make_gauge("Haptic Feedback (P2)", summary["haptic_health"], f"Avg Jitter {summary['mean_haptic_jitter_ms']:.1f} ms | ≤10ms"),
        width="stretch",
        theme=None,
    )
    st.plotly_chart(
        make_gauge("4K Stereo Video (P3)", summary["video_health"], f"Avg {summary['mean_video_rtt_ms']:.1f} ms | Target ≤150ms"),
        width="stretch",
        theme=None,
    )

# --- Bottom Panel: Live Safety Event Log + Telemetry CSV Export ---
log_col, dl_col = st.columns([4, 1])
with log_col:
    st.subheader("Live Safety & Routing Event Log")
with dl_col:
    st.download_button(
        label="Export Telemetry CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"telesurgery_noc_{int(distance_km)}km.csv",
        mime="text/csv",
        width="stretch",
    )

st.markdown(render_event_log(events), unsafe_allow_html=True)

st.divider()
st.subheader("Monte Carlo Distance Sweep (50 km – 2000 km)")
st.caption("Statistical comparison of 5G URLLC Network Slicing ON vs. OFF across multiple random seeds.")

mc_col1, mc_col2, mc_col3 = st.columns([2, 1.5, 1])
with mc_col1:
    mc_congestion = st.slider("Sweep Congestion Load", 0.30, 0.95, 0.80, step=0.05)
with mc_col2:
    mc_trials = st.selectbox("Trials per Distance", [3, 5, 10], index=1)
with mc_col3:
    st.write("")
    run_mc = st.button("Run Monte Carlo Sweep", type="primary", width="stretch")

if run_mc or "mc_df" in st.session_state:
    if run_mc:
        with st.spinner("Running multi-seed distance sweep..."):
            st.session_state["mc_df"] = cached_monte_carlo(
                float(mc_congestion), bool(failover_enabled), int(mc_trials)
            )
    mc_df = st.session_state["mc_df"]

    c_left, c_right = st.columns(2)

    fig_safe = go.Figure()
    for mode, color in [("5G URLLC Slice (ON)", "#10b981"), ("Standard 5G (OFF)", "#ef4444")]:
        sub = mc_df[mc_df["mode"] == mode]
        fig_safe.add_trace(
            go.Scatter(
                x=sub["distance_km"],
                y=sub["mean_safe_pct"],
                mode="lines+markers",
                name=mode,
                line=dict(color=color, width=2.5),
            )
        )
    fig_safe.update_layout(
        title=dict(text="Safe Operating Envelope (%) vs. Distance", y=0.96, x=0.5, xanchor="center"),
        paper_bgcolor="#0b1222",
        plot_bgcolor="#070b14",
        font=dict(color="#cbd5e1", size=11),
        xaxis_title="Distance (km)",
        yaxis_title="Safe Envelope (%)",
        yaxis_range=[0, 105],
        height=380,
        margin=dict(l=45, r=20, t=80, b=45),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    fig_safe.update_xaxes(gridcolor="#1e293b")
    fig_safe.update_yaxes(gridcolor="#1e293b")
    c_left.plotly_chart(fig_safe, width="stretch", theme=None)

    fig_rtt = go.Figure()
    for mode, color in [("5G URLLC Slice (ON)", "#38bdf8"), ("Standard 5G (OFF)", "#f59e0b")]:
        sub = mc_df[mc_df["mode"] == mode]
        fig_rtt.add_trace(
            go.Scatter(
                x=sub["distance_km"],
                y=sub["mean_rtt_ms"],
                mode="lines+markers",
                name=mode,
                line=dict(color=color, width=2.5),
            )
        )
    fig_rtt.add_hline(y=thresholds.safe_rtt_ms, line_dash="dash", line_color="#f59e0b")
    fig_rtt.add_hline(y=thresholds.halt_rtt_ms, line_dash="dash", line_color="#ef4444")
    fig_rtt.update_layout(
        title=dict(text="Mean Control RTT (ms) vs. Distance", y=0.96, x=0.5, xanchor="center"),
        paper_bgcolor="#0b1222",
        plot_bgcolor="#070b14",
        font=dict(color="#cbd5e1", size=11),
        xaxis_title="Distance (km)",
        yaxis_title="Mean RTT (ms)",
        height=380,
        margin=dict(l=45, r=20, t=80, b=45),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    fig_rtt.update_xaxes(gridcolor="#1e293b")
    fig_rtt.update_yaxes(gridcolor="#1e293b")
    c_right.plotly_chart(fig_rtt, width="stretch", theme=None)