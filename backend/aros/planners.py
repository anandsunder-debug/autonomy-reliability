"""Agent-side planners. Inputs: topology structure + contracted telemetry only."""
import math
import random
import time

ACTION_BY_KIND = {"network": "reroute_path", "api": "shed_ingress_load", "worker": "scale_worker",
                  "database": "shed_database_load", "cache": "shift_cache_traffic"}


class AgentView:
    """Last-known telemetry per node (dropped series keep the previous value)."""
    def __init__(self, n):
        self.p = [None] * n
        self.lat = [None] * n
        self.err = [None] * n
        self.mem = [None] * n
        self.p_hist = [[] for _ in range(n)]
        self.mem_hist = [[] for _ in range(n)]

    def ingest(self, obs):
        for i, o in enumerate(obs):
            if o is None:
                continue
            self.p[i], self.lat[i], self.err[i], _, self.mem[i] = o
            h = self.p_hist[i]
            h.append(o[0])
            if len(h) > 4:
                h.pop(0)
            m = self.mem_hist[i]
            m.append(o[4])
            if len(m) > 4:
                m.pop(0)


def _action_for(topo, view, i):
    if topo.kinds[i] == "worker":
        m = view.mem_hist[i]
        if len(m) >= 3 and (m[-1] - m[0]) / (len(m) - 1) >= 30:
            return "restart_worker"
    return ACTION_BY_KIND[topo.kinds[i]]


def rank_structural(topo, view, top_k=5):
    """Bitset reachability ranking; O(candidates * affected) per cycle, not O(V^2)."""
    p = view.p
    hot = 0
    for i, v in enumerate(p):
        if v is not None and v >= .6:
            hot |= 1 << i
    out = []
    for i, v in enumerate(p):
        if v is None or v < .5:
            continue
        aff = topo.reach[i] & hot
        cnt = aff.bit_count()
        tot = 0.0
        m = aff
        while m:
            low = m & -m
            tot += p[low.bit_length() - 1]
            m ^= low
        up = 0.0
        for d in topo.deps[i]:
            if p[d] is not None and p[d] - .6 > up:
                up = p[d] - .6
        score = v + .05 * math.log2(1 + cnt) + (.1 * tot / cnt if cnt else 0) - .6 * up
        out.append((round(score, 6), i, cnt))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out[:top_k] if top_k else out


def rank_legacy(topo, view):
    """Faithful port of AROS v0.9 rank_root_causes (per-node DFS closure + linear lookups)."""
    nodes = [(topo.ids[i], view.p[i] or 0.0) for i in range(topo.n)]
    downstream = {topo.ids[i]: {topo.ids[c] for c in topo.children[i]} for i in range(topo.n)}
    for nid, _ in nodes:
        seen, stack = set(), list(downstream[nid])
        while stack:
            nxt = stack.pop()
            if nxt not in seen:
                seen.add(nxt)
                stack.extend(downstream[nxt])
        downstream[nid] = seen
    out = []
    for nid, pr in nodes:
        affected = [x for x in downstream[nid] if next(y for y in nodes if y[0] == x)[1] > .25]
        propagation = sum(next(y for y in nodes if y[0] == x)[1] for x in affected)
        out.append((pr + .08 * propagation + .015 * len(affected), nid))
    return sorted(out, key=lambda x: (-x[0], x[1]))[:5]


class Planner:
    def __init__(self, strategy, topo, seed, inject_tick):
        self.strategy, self.topo = strategy, topo
        self.prediction = None
        self.assess_s = 0.0
        rng = random.Random(seed * 31 + 7)
        self.random_tick = inject_tick + rng.randint(1, 4)
        self.rng = rng

    def plan(self, view, tick, min_pressure, per_tick, cooldown):
        s = self.strategy
        self.assess_s = 0.0
        if s == "structural":
            return self._structural(view, tick, min_pressure, per_tick, cooldown)
        if s == "fixed_threshold":
            return self._fixed(view, cooldown)
        if s == "random":
            return self._random(view, tick)
        return {"hypotheses": [], "proposals": [], "margin": 0.0, "basis": "never intervenes"}

    def _hyps(self, ranked):
        return [{"node": self.topo.ids[i], "score": sc, "affected_downstream": c} for sc, i, c in ranked[:5]]

    def _structural(self, view, tick, min_pressure, per_tick, cooldown):
        a = time.perf_counter()
        ranked = rank_structural(self.topo, view, top_k=0)
        self.assess_s = time.perf_counter() - a
        if self.prediction is None:
            for sc, i, _ in ranked[:10]:
                h = view.p_hist[i]
                if len(h) >= 3:
                    slope = (h[-1] - h[0]) / (len(h) - 1)
                    if .65 <= h[-1] < .9 and slope >= .025:
                        self.prediction = {"node": self.topo.ids[i], "recorded_tick": tick,
                                           "predicted_breach_tick": tick + math.ceil((.9 - h[-1]) / slope),
                                           "basis": "pressure>=0.65 and 3-tick slope>=0.025"}
                        break
        margin = (ranked[0][0] - ranked[1][0]) if len(ranked) > 1 else (ranked[0][0] if ranked else 0.0)
        props = [{"target": i, "action": _action_for(self.topo, view, i)}
                 for sc, i, _ in ranked if view.p[i] >= min_pressure and i not in cooldown][:per_tick]
        return {"hypotheses": self._hyps(ranked), "proposals": props, "margin": round(margin, 6),
                "basis": "bitset reachability + upstream-victim penalty"}

    def _fixed(self, view, cooldown):
        lats = [(l, i) for i, l in enumerate(view.lat) if l is not None and i not in cooldown]
        lats.sort(reverse=True)
        hyps = [{"node": self.topo.ids[i], "score": round(l, 2), "affected_downstream": None} for l, i in lats[:5]]
        props = [{"target": lats[0][1], "action": ACTION_BY_KIND[self.topo.kinds[lats[0][1]]]}] if lats and lats[0][0] >= 300 else []
        return {"hypotheses": hyps, "proposals": props, "margin": 1.0, "basis": "latency_ms>=300 on max node"}

    def _random(self, view, tick):
        if tick != self.random_tick:
            return {"hypotheses": [], "proposals": [], "margin": 1.0, "basis": f"waiting for random tick {self.random_tick}"}
        i = self.rng.randrange(self.topo.n)
        return {"hypotheses": [], "proposals": [{"target": i, "action": ACTION_BY_KIND[self.topo.kinds[i]]}],
                "margin": 1.0, "basis": "uniform random node"}
