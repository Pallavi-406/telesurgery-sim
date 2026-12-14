from typing import Any
import numpy as np
import pandas as pd
import simpy

from src.channel import GilbertElliottChannel, build_dual_topology, sample_stream_rtts
from src.config import SafetyThresholds, SimulationConfig


def run_simulation(
    config: SimulationConfig,
    thresholds: SafetyThresholds | None = None,
) -> tuple[pd.DataFrame, dict[str, Any], list[dict[str, str]]]:
    """Run multi-stream 5G tele-surgery simulation with automatic route failover."""
    thresholds = thresholds or SafetyThresholds()
    rng = np.random.default_rng(config.seed)

    _, primary_hops, backup_hops = build_dual_topology(
        config.distance_km, config.failover_extra_km, config.fiber_prop_ms_per_km
    )
    channel = GilbertElliottChannel(config.congestion_load, config.slicing_enabled)

    env = simpy.Environment()
    records: list[dict[str, Any]] = []
    events: list[dict[str, str]] = [
        {
            "Time (s)": "0.000",
            "Severity": "INFO",
            "Route": "PRIMARY",
            "Event": (
                f"Session initialized ({config.distance_km:.0f} km | "
                f"5G URLLC Slice: {'ON' if config.slicing_enabled else 'OFF'} | "
                f"Auto-Failover: {'ON' if config.failover_enabled else 'OFF'})"
            ),
        }
    ]

    def telemetry_loop():
        interval = 1.0 / config.control_hz
        prev_ctrl_rtt: float | None = None
        prev_hap_rtt: float | None = None
        consecutive_drops = 0
        degraded_streak = 0
        clean_streak = 0
        on_backup = False
        failover_count = 0
        pkt_id = 0

        while env.now < config.duration_sec:
            pkt_id += 1
            dropped, ch_state = channel.step(rng, on_backup=on_backup)
            active_hops = backup_hops if on_backup else primary_hops

            if dropped:
                consecutive_drops += 1
                degraded_streak += 1
                clean_streak = 0
                ctrl_rtt = hap_rtt = vid_rtt = np.nan
                ctrl_jitter = hap_jitter = np.nan
            else:
                consecutive_drops = 0
                rtts = sample_stream_rtts(config, active_hops, ch_state, on_backup, rng)
                ctrl_rtt = rtts["control_rtt_ms"]
                hap_rtt = rtts["haptic_rtt_ms"]
                vid_rtt = rtts["video_rtt_ms"]

                ctrl_jitter = 0.0 if prev_ctrl_rtt is None else abs(ctrl_rtt - prev_ctrl_rtt)
                hap_jitter = 0.0 if prev_hap_rtt is None else abs(hap_rtt - prev_hap_rtt)
                prev_ctrl_rtt = ctrl_rtt
                prev_hap_rtt = hap_rtt

                if ctrl_rtt > thresholds.safe_rtt_ms or ctrl_jitter > thresholds.safe_jitter_ms:
                    degraded_streak += 1
                    clean_streak = 0
                else:
                    degraded_streak = 0
                    clean_streak += 1

            # Dynamic failover switch on sustained degradation
            if config.failover_enabled and not on_backup and (degraded_streak >= 4 or consecutive_drops >= 2):
                on_backup = True
                failover_count += 1
                degraded_streak = 0
                events.append(
                    {
                        "Time (s)": f"{env.now:.3f}",
                        "Severity": "FAILOVER",
                        "Route": "BACKUP",
                        "Event": "Primary backbone degraded — rerouted live streams to Backup Fiber.",
                    }
                )
            elif on_backup and clean_streak >= 40:
                on_backup = False
                clean_streak = 0
                events.append(
                    {
                        "Time (s)": f"{env.now:.3f}",
                        "Severity": "RECOVERY",
                        "Route": "PRIMARY",
                        "Event": "Primary link stabilized — restored traffic to Primary Fiber.",
                    }
                )

            # Clinical safety state evaluation
            if (
                consecutive_drops >= thresholds.max_consecutive_drops
                or (not dropped and ctrl_rtt > thresholds.halt_rtt_ms)
                or (not dropped and hap_jitter > thresholds.halt_jitter_ms)
            ):
                safety_state = "EMERGENCY_HALT"
                if len(events) < 60:
                    reason = (
                        f"{consecutive_drops} consecutive drops"
                        if dropped
                        else f"RTT={ctrl_rtt:.1f}ms / Haptic Jitter={hap_jitter:.1f}ms"
                    )
                    events.append(
                        {
                            "Time (s)": f"{env.now:.3f}",
                            "Severity": "HALT",
                            "Route": "BACKUP" if on_backup else "PRIMARY",
                            "Event": f"Safe Clutch Lock triggered ({reason}).",
                        }
                    )
            elif (
                dropped
                or ctrl_rtt > thresholds.safe_rtt_ms
                or hap_jitter > thresholds.safe_jitter_ms
            ):
                safety_state = "CAUTION"
            else:
                safety_state = "SAFE"

            records.append(
                {
                    "time_sec": round(env.now, 4),
                    "packet_id": pkt_id,
                    "route": "BACKUP" if on_backup else "PRIMARY",
                    "control_rtt_ms": ctrl_rtt,
                    "haptic_rtt_ms": hap_rtt,
                    "video_rtt_ms": vid_rtt,
                    "jitter_ms": ctrl_jitter,
                    "haptic_jitter_ms": hap_jitter,
                    "dropped": dropped,
                    "channel_state": ch_state,
                    "safety_state": safety_state,
                }
            )
            yield env.timeout(interval)

    env.process(telemetry_loop())
    env.run(until=config.duration_sec)

    df = pd.DataFrame(records)
    total = max(1, len(df))
    valid_ctrl = df["control_rtt_ms"].dropna()
    valid_jitter = df["jitter_ms"].dropna()
    valid_hap_j = df["haptic_jitter_ms"].dropna()
    valid_vid = df["video_rtt_ms"].dropna()

    # Stream health scores (0 - 100%) for the 3 radial QoS gauges
    ctrl_health = 100.0 * (
        (~df["dropped"]) & (df["control_rtt_ms"] <= thresholds.safe_rtt_ms)
    ).sum() / total
    haptic_health = 100.0 * (
        (~df["dropped"]) & (df["haptic_jitter_ms"] <= thresholds.safe_jitter_ms)
    ).sum() / total
    video_health = 100.0 * (
        (~df["dropped"]) & (df["video_rtt_ms"] <= thresholds.video_max_rtt_ms)
    ).sum() / total

    summary = {
        "total_packets": len(df),
        "primary_hops": primary_hops,
        "backup_hops": backup_hops,
        "safe_pct": 100.0 * (df["safety_state"] == "SAFE").sum() / total,
        "caution_pct": 100.0 * (df["safety_state"] == "CAUTION").sum() / total,
        "halt_pct": 100.0 * (df["safety_state"] == "EMERGENCY_HALT").sum() / total,
        "emergency_halts": int((df["safety_state"] == "EMERGENCY_HALT").sum()),
        "packet_loss_pct": 100.0 * df["dropped"].sum() / total,
        "mean_rtt_ms": float(valid_ctrl.mean()) if not valid_ctrl.empty else 0.0,
        "p95_rtt_ms": float(valid_ctrl.quantile(0.95)) if not valid_ctrl.empty else 0.0,
        "mean_jitter_ms": float(valid_jitter.mean()) if not valid_jitter.empty else 0.0,
        "mean_haptic_jitter_ms": float(valid_hap_j.mean()) if not valid_hap_j.empty else 0.0,
        "mean_video_rtt_ms": float(valid_vid.mean()) if not valid_vid.empty else 0.0,
        "control_health": float(ctrl_health),
        "haptic_health": float(haptic_health),
        "video_health": float(video_health),
        "failover_count": int(sum(1 for e in events if e["Severity"] == "FAILOVER")),
        "backup_usage_pct": 100.0 * (df["route"] == "BACKUP").sum() / total,
        "final_route": df["route"].iloc[-1] if not df.empty else "PRIMARY",
    }

    return df, summary, events

def run_monte_carlo_sweep(
    congestion_load: float = 0.75,
    failover_enabled: bool = True,
    trials_per_point: int = 5,
    duration_sec: float = 3.0,
    base_seed: int = 100,
) -> pd.DataFrame:
    """Compare 5G URLLC Slicing ON vs. OFF from 50 km to 2000 km across multiple seeds."""
    distances = [50, 250, 500, 750, 1000, 1250, 1500, 1750, 2000]
    thresholds = SafetyThresholds()
    rows: list[dict[str, Any]] = []

    for slicing in (True, False):
        mode_label = "5G URLLC Slice (ON)" if slicing else "Standard 5G (OFF)"
        for dist in distances:
            safe_vals, rtt_vals, halt_vals = [], [], []
            for t in range(trials_per_point):
                cfg = SimulationConfig(
                    distance_km=float(dist),
                    congestion_load=congestion_load,
                    slicing_enabled=slicing,
                    failover_enabled=failover_enabled,
                    duration_sec=duration_sec,
                    seed=base_seed + t,
                )
                _, summary, _ = run_simulation(cfg, thresholds)
                safe_vals.append(summary["safe_pct"])
                rtt_vals.append(summary["mean_rtt_ms"])
                halt_vals.append(summary["emergency_halts"])

            rows.append(
                {
                    "distance_km": dist,
                    "mode": mode_label,
                    "mean_safe_pct": float(np.mean(safe_vals)),
                    "mean_rtt_ms": float(np.mean(rtt_vals)),
                    "avg_halts": float(np.mean(halt_vals)),
                }
            )

    return pd.DataFrame(rows)