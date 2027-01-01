"""Ground-truth fleet simulator with multiple fault families. Never read by the agent."""
import random

FAMILIES = {
    "worker_saturation": {"label": "Worker saturation", "kinds": ["worker"], "remedy": "scale_worker",
                          "description": "A worker pool's queue grows with a visible precursor ramp; cascades to APIs."},
    "database_slowdown": {"label": "Database slowdown cascade", "kinds": ["database"], "remedy": "shed_database_load",
                          "description": "A database degrades and drags dependent caches, workers and APIs with it."},
    "network_partition": {"label": "Network partition", "kinds": ["network"], "remedy": "reroute_path",
                          "description": "An ingress path abruptly drops packets — no precursor, high error rate."},
    "cache_stampede": {"label": "Cache stampede", "kinds": ["cache"], "remedy": "shift_cache_traffic",
                       "description": "A cache collapses and induces load upstream onto its database (hard attribution case)."},
    "memory_leak": {"label": "Memory leak", "kinds": ["worker"], "remedy": "restart_worker",
                    "description": "A worker slowly leaks memory; scaling only buys time, a restart fixes it."},
    "multi_fault": {"label": "Multi-fault (saturation + DB)", "kinds": ["worker", "database"], "remedy": None,
                    "description": "Two independent faults in different regions of the graph at once."},
    "healthy_control": {"label": "Healthy control", "kinds": [], "remedy": None,
                        "description": "No fault. Any intervention is a false intervention."},
}
MULTI = [("worker_saturation", "worker"), ("database_slowdown", "database")]


def is_healthy(p, lat, err):
    return p <= .9 and lat <= 200 and err <= .02


class FleetSimulator:
    def __init__(self, topo, family, severity, seed, inject_tick):
        if family not in FAMILIES:
            raise ValueError(f"unknown fault family: {family}")
        self.topo, self.family, self.sev, self.inject_tick = topo, family, severity, inject_tick
        self.rng = random.Random(seed * 7919 + 17)
        n = topo.n
        self.base = [self.rng.uniform(.22, .5) for _ in range(n)]
        self.fault = [0.0] * n
        self.induced = [0.0] * n
        self.relief = [0.0] * n
        self.mem = [256.0 if k == "worker" else 0.0 for k in topo.kinds]
        self.replicas = [2] * n
        self.p = [0.0] * n
        self.lat = [0.0] * n
        self.err = [0.0] * n
        self.queue = [0] * n
        self.history = []
        self.applied = []
        specs = MULTI if family == "multi_fault" else [(family, k) for k in FAMILIES[family]["kinds"]]
        self.origins = []
        for fam, kind in specs:
            pool = [i for i in topo.of_kind(kind) if topo.children[i]] or topo.of_kind(kind)
            pool = [i for i in pool if i not in [o["node"] for o in self.origins]]
            node = pool[self.rng.randrange(len(pool))]
            self.origins.append({"node": node, "family": fam, "remedy": FAMILIES[fam]["remedy"],
                                 "mitigated": False, "mitigated_tick": None})

    def _advance_faults(self, tick):
        s = self.sev
        for o in self.origins:
            i = o["node"]
            if o["mitigated"]:
                self.fault[i] *= .5
                for d in self.topo.deps[i]:
                    self.induced[d] *= .5
                continue
            if tick < self.inject_tick:
                continue
            fam = o["family"]
            if fam == "worker_saturation":
                self.fault[i] = min(1.1, self.fault[i] + .07 * s)
            elif fam == "database_slowdown":
                self.fault[i] = min(1.1, self.fault[i] + .06 * s)
            elif fam == "memory_leak":
                self.fault[i] = min(1.1, self.fault[i] + .04 * s)
                self.mem[i] += 64 * s
            elif fam == "network_partition":
                self.fault[i] = .75 * s
            elif fam == "cache_stampede":
                self.fault[i] = .72 * s
                for d in self.topo.deps[i]:
                    self.induced[d] = .45 * s

    def step(self, tick):
        self._advance_faults(tick)
        jit = self.rng.uniform
        p, lat, err, queue = self.p, self.lat, self.err, self.queue
        partitioned = {o["node"] for o in self.origins if o["family"] == "network_partition"
                       and not o["mitigated"] and tick >= self.inject_tick}
        for i in range(self.topo.n):
            up = 0.0
            for d in self.topo.deps[i]:
                ex = p[d] - .6
                if ex > up:
                    up = ex
            v = self.base[i] + jit(-.015, .015) + self.fault[i] + self.induced[i] - self.relief[i] + .7 * up
            v = min(1.6, max(.05, v))
            p[i] = v
            lat[i] = 30 + 60 * v + 900 * max(0.0, v - .75) ** 1.6
            e = .001 + .5 * max(0.0, v - .95) ** 1.3
            if i in partitioned:
                e += .25 * self.sev
            err[i] = e
            queue[i] = int(max(0.0, v - .55) * 180)
        self.relief = [r * .6 for r in self.relief]
        snap = (list(p), list(lat), list(err), list(queue), list(self.mem))
        self.history.append(snap)
        return snap

    def healthy_mask(self):
        return [is_healthy(self.p[i], self.lat[i], self.err[i]) for i in range(self.topo.n)]

    def apply(self, target, action, tick, action_id):
        """Simulator-side effect of an executed action (ground truth)."""
        self.relief[target] += .3
        if action == "scale_worker":
            self.replicas[target] += 1
        match = None
        for o in self.origins:
            if o["node"] == target and o["remedy"] == action and not o["mitigated"]:
                o["mitigated"], o["mitigated_tick"] = True, tick
                if action == "restart_worker":
                    self.mem[target] = 256.0
                match = o["family"]
        self.applied.append({"action_id": action_id, "target": target, "action": action,
                             "tick": tick, "remedied_fault": match})
        return match
