"""Scale benchmark: full lifecycle cycles and ranker comparison across topology sizes."""
import math
import time

from .topology import generate_topology
from .simulation import FleetSimulator
from .planners import AgentView, rank_structural, rank_legacy
from .engine import run_episode

LEGACY_CAP = 2000


def _ms(fn, repeat=3):
    best = None
    for _ in range(repeat):
        a = time.perf_counter()
        fn()
        d = (time.perf_counter() - a) * 1000
        best = d if best is None else min(best, d)
    return best


def benchmark(sizes, registry, seed=2027):
    rows, measured = [], []
    for n in sizes:
        topo = generate_topology(n, seed)
        reach_ms = _ms(topo.build_reach, 1)
        sim = FleetSimulator(topo, "database_slowdown", 1.2, seed, 2)
        for t in range(1, 9):
            sim.step(t)
        view = AgentView(topo.n)
        view.ingest([(sim.p[i], sim.lat[i], sim.err[i], sim.queue[i], sim.mem[i]) for i in range(topo.n)])
        bitset_ms = _ms(lambda: rank_structural(topo, view, top_k=0))
        if n <= LEGACY_CAP:
            legacy_ms = _ms(lambda: rank_legacy(topo, view), 1)
            measured.append((n, legacy_ms))
            projected = False
        elif len(measured) >= 2:
            (n1, l1), (n2, l2) = measured[-2], measured[-1]
            k = math.log(l2 / l1) / math.log(n2 / n1)
            legacy_ms, projected = l2 * (n / n2) ** k, True
        else:
            legacy_ms, projected = None, True
        ep = run_episode({"size": n, "seed": seed, "fault_family": "database_slowdown", "severity": 1.0, "ticks": 20,
                          "planner": "aros-structural", "telemetry": "synthetic-prometheus",
                          "actuators": ["sim-k8s-operator", "sim-service-mesh", "sim-db-governor"],
                          "mode": "simulation", "allowed_actions": ["scale_worker", "restart_worker", "shed_ingress_load",
                                                                     "shed_database_load", "shift_cache_traffic", "reroute_path"],
                          "action_budget": 5, "per_tick": 1, "min_pressure": .75, "min_margin": .02}, registry)
        perf = ep["performance"]
        rows.append({"nodes": topo.n, "edges": len(topo.edges), "reach_build_ms": round(reach_ms, 3),
                     "bitset_rank_ms": round(bitset_ms, 3),
                     "legacy_rank_ms": round(legacy_ms, 2) if legacy_ms else None, "legacy_projected": projected,
                     "speedup": round(legacy_ms / bitset_ms, 1) if legacy_ms and bitset_ms else None,
                     "cycle_mean_ms": perf["cycle_mean_ms"], "cycle_p95_ms": perf["cycle_p95_ms"],
                     "node_cycles_per_sec": perf["node_cycles_per_sec"], "episode_total_ms": perf["total_ms"],
                     "verdict": ep["evaluation"]["verdict"]})
    return {"seed": seed, "legacy_cap": LEGACY_CAP, "rows": rows}
