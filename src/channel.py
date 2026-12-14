import networkx as nx
import numpy as np
from src.config import SimulationConfig


def build_dual_topology(
    distance_km: float,
    failover_extra_km: float,
    fiber_prop_ms_per_km: float,
) -> tuple[nx.Graph, int, int]:
    """Build a multi-hop topology with both Primary and Backup core routes."""
    graph = nx.Graph()
    primary_core_hops = max(2, int(distance_km // 250) + 1)
    backup_core_hops = primary_core_hops + 1

    # Edge access nodes
    graph.add_edge("Surgeon Console", "Local 5G gNodeB", route="shared", prop_ms=0.4)
    graph.add_edge("Local 5G gNodeB", "Local Edge MEC", route="shared", prop_ms=0.6)
    graph.add_edge("Remote Edge MEC", "Remote 5G gNodeB", route="shared", prop_ms=0.6)
    graph.add_edge("Remote 5G gNodeB", "Surgical Robot", route="shared", prop_ms=0.4)

    # Primary fiber backbone
    p_hop_ms = (distance_km / primary_core_hops) * fiber_prop_ms_per_km
    prev = "Local Edge MEC"
    for i in range(primary_core_hops):
        node = f"Primary Core {i + 1}"
        graph.add_edge(prev, node, route="primary", prop_ms=round(p_hop_ms, 3))
        prev = node
    graph.add_edge(prev, "Remote Edge MEC", route="primary", prop_ms=round(p_hop_ms, 3))

    # Backup failover fiber backbone (slightly longer, lower congestion)
    b_hop_ms = ((distance_km + failover_extra_km) / backup_core_hops) * fiber_prop_ms_per_km
    prev = "Local Edge MEC"
    for i in range(backup_core_hops):
        node = f"Backup Core {i + 1}"
        graph.add_edge(prev, node, route="backup", prop_ms=round(b_hop_ms, 3))
        prev = node
    graph.add_edge(prev, "Remote Edge MEC", route="backup", prop_ms=round(b_hop_ms, 3))

    primary_total_hops = 4 + primary_core_hops + 1
    backup_total_hops = 4 + backup_core_hops + 1
    return graph, primary_total_hops, backup_total_hops


class GilbertElliottChannel:
    """Two-state Markov chain (GOOD/BAD) for realistic burst packet loss."""

    def __init__(self, congestion_load: float, slicing_enabled: bool):
        self.state = "GOOD"
        if slicing_enabled:
            self.p_good_to_bad = 0.002 + 0.008 * congestion_load
            self.p_bad_to_good = 0.65
            self.loss_good = 0.00005
            self.loss_bad = 0.06
        else:
            self.p_good_to_bad = 0.012 + 0.065 * (congestion_load ** 2)
            self.p_bad_to_good = max(0.15, 0.50 - 0.30 * congestion_load)
            self.loss_good = 0.0006
            self.loss_bad = 0.35

    def step(self, rng: np.random.Generator, on_backup: bool = False) -> tuple[bool, str]:
        """Advance Markov state by one tick and return (is_dropped, state)."""
        # Backup fiber path carries lower background utilization
        enter_bad = self.p_good_to_bad * (0.45 if on_backup else 1.0)
        exit_bad = min(0.85, self.p_bad_to_good * (1.35 if on_backup else 1.0))

        if self.state == "GOOD":
            if rng.random() < enter_bad:
                self.state = "BAD"
        else:
            if rng.random() < exit_bad:
                self.state = "GOOD"

        drop_prob = self.loss_good if self.state == "GOOD" else self.loss_bad
        if on_backup:
            drop_prob *= 0.5
        return bool(rng.random() < drop_prob), self.state


def sample_stream_rtts(
    config: SimulationConfig,
    num_hops: int,
    channel_state: str,
    on_backup: bool,
    rng: np.random.Generator,
) -> dict[str, float]:
    """Compute RTTs for Control (P1), Haptics (P2), and 4K Video (P3) streams."""
    eff_distance = config.distance_km + (config.failover_extra_km if on_backup else 0.0)
    prop_rtt = 2.0 * eff_distance * config.fiber_prop_ms_per_km
    base_air = (
        config.urllc_base_rtt_ms
        if config.slicing_enabled
        else config.standard_5g_base_rtt_ms
    )

    eff_congestion = config.congestion_load * (0.55 if on_backup else 1.0)

    if config.slicing_enabled:
        rho_ctrl = min(0.55, eff_congestion * 0.32)
        rho_video = min(0.82, eff_congestion * 0.72)
        svc_ms = 0.55
    else:
        rho_ctrl = min(0.95, eff_congestion)
        rho_video = min(0.97, eff_congestion * 1.04)
        svc_ms = 1.75

    q_ctrl = float(rng.exponential(scale=(svc_ms * (rho_ctrl / max(0.05, 1.0 - rho_ctrl))) * num_hops))
    q_haptic = q_ctrl * float(rng.uniform(0.95, 1.18)) + float(rng.exponential(0.8))
    q_video = float(rng.exponential(scale=(2.2 * (rho_video / max(0.04, 1.0 - rho_video))) * num_hops))

    burst_pen = float(rng.uniform(14.0, 42.0)) if channel_state == "BAD" else 0.0

    return {
        "control_rtt_ms": prop_rtt + base_air + q_ctrl + burst_pen,
        "haptic_rtt_ms": prop_rtt + base_air + q_haptic + burst_pen * 1.1,
        "video_rtt_ms": prop_rtt + base_air + 12.0 + q_video + burst_pen * 1.25,
    }