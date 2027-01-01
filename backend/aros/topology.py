"""Seeded layered service-topology generator (synthetic, deterministic)."""
import hashlib
import json
import random

KIND_ORDER = ("network", "database", "cache", "worker", "api")  # causal topological order
COLUMN = {"network": 0, "api": 1, "worker": 2, "cache": 3, "database": 4}
SHARES = {"network": .05, "database": .15, "cache": .15, "api": .25}


class Topology:
    def __init__(self, nodes, edges):
        self.nodes = nodes
        self.edges = edges
        self.n = len(nodes)
        self.deps = [[] for _ in nodes]
        self.children = [[] for _ in nodes]
        for s, t in edges:
            self.deps[t].append(s)
            self.children[s].append(t)
        self.kinds = [nd["kind"] for nd in nodes]
        self.ids = [nd["id"] for nd in nodes]
        self.reach = None
        self.digest = hashlib.sha256(json.dumps([self.ids, edges], separators=(",", ":")).encode()).hexdigest()

    def build_reach(self):
        """Transitive downstream closure as Python-int bitsets, O(V+E) word ops."""
        reach = [0] * self.n
        for i in range(self.n - 1, -1, -1):  # index order is topological
            r = 0
            for c in self.children[i]:
                r |= (1 << c) | reach[c]
            reach[i] = r
        self.reach = reach
        return reach

    def of_kind(self, kind):
        return [i for i, k in enumerate(self.kinds) if k == kind]


def generate_topology(size: int, seed: int) -> Topology:
    if not 10 <= size <= 5000:
        raise ValueError("size must be between 10 and 5000")
    rng = random.Random(seed)
    counts = {k: max(1, round(size * s)) for k, s in SHARES.items()}
    counts["worker"] = max(1, size - sum(counts.values()))
    nodes, index = [], {}
    for kind in KIND_ORDER:
        index[kind] = []
        for i in range(counts[kind]):
            index[kind].append(len(nodes))
            nodes.append({"id": f"{kind}-{i:04d}", "kind": kind, "col": COLUMN[kind],
                          "y": round((i + .5) / counts[kind], 5)})
    edges = set()

    def link(src, tgt, lo, hi, prob=1.0):
        S, T = index[src], index[tgt]
        for j, t in enumerate(T):
            if rng.random() > prob:
                continue
            center = int(j / len(T) * len(S))
            window = max(2, len(S) // 10)
            pool = list(range(max(0, center - window), min(len(S), center + window + 1)))
            for s in rng.sample(pool, min(rng.randint(lo, hi), len(pool))):
                edges.add((S[s], t))

    link("database", "cache", 1, 1)
    link("database", "worker", 1, 2)
    link("cache", "worker", 1, 1, .5)
    link("worker", "api", 1, 3)
    link("cache", "api", 1, 1, .4)
    link("network", "api", 1, 1)
    return Topology(nodes, sorted(edges))
