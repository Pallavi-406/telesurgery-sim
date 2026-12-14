from dataclasses import dataclass


@dataclass
class SafetyThresholds:
    """Clinical tele-surgery safety bounds (round-trip)."""
    safe_rtt_ms: float = 100.0
    halt_rtt_ms: float = 200.0
    safe_jitter_ms: float = 10.0
    halt_jitter_ms: float = 25.0
    max_consecutive_drops: int = 3
    video_max_rtt_ms: float = 150.0


@dataclass
class SimulationConfig:
    """User-configurable 5G Mission Control parameters."""
    distance_km: float = 500.0
    congestion_load: float = 0.70       # Background utilization (0.10 to 0.95)
    slicing_enabled: bool = True        # 5G URLLC dedicated network slice
    failover_enabled: bool = True       # Automatic backup fiber rerouting
    failover_extra_km: float = 120.0    # Backup path physical detour
    duration_sec: float = 10.0
    control_hz: int = 100
    seed: int = 42

    # Physical constants
    fiber_prop_ms_per_km: float = 0.005  # ~5 microseconds per km (one-way)
    urllc_base_rtt_ms: float = 8.0
    standard_5g_base_rtt_ms: float = 22.0