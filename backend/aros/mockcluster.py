"""In-process mock Kubernetes + Prometheus cluster backed by the ground-truth simulator.

Serves the same JSON shapes as the Kubernetes REST API and Prometheus HTTP API so the
real HTTP adapter path is exercised. Synthetic — not a real cluster.
"""
import hashlib
import re
import time
import uuid
from collections import OrderedDict

NAMESPACE = {"network": "edge", "api": "frontend", "worker": "workers", "cache": "cache", "database": "data"}
METRICS = ("aros_pressure_ratio", "aros_request_latency_ms", "aros_error_ratio", "aros_queue_depth", "aros_memory_mb")
_QUERY = re.compile(r"^\s*(?:(avg|max|min|sum)\s+by\s*\(\s*deployment\s*\)\s*\(\s*)?([a-z_]+)(\{[^}]*\})?\s*\)?\s*$")
_LABEL = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


def _hash(s, n=10):
    return hashlib.sha1(s.encode()).hexdigest()[:n]


class MockCluster:
    def __init__(self, topo, sim):
        self.id = uuid.uuid4().hex[:12]
        self.topo, self.sim = topo, sim
        self.tick = 0
        self.created = time.time()
        self.log = []
        self.timeline = []
        self.applied_keys = {}
        self.restarted = {}
        self.index = {(NAMESPACE[k], i_d): i for i, (k, i_d) in enumerate(zip(topo.kinds, topo.ids))}
        self.node_names = [f"node-pool-a-{j:03d}" for j in range(3 + topo.n // 60)]
        self.stats = {"requests": 0, "bytes": 0, "writes": 0, "denied": 0}

    def record(self, method, path, status, ms, size):
        self.stats["requests"] += 1
        self.stats["bytes"] += size
        self.log.append({"tick": self.tick, "method": method, "path": path, "status": status,
                         "ms": round(ms, 3), "bytes": size})
        if len(self.log) > 600:
            self.log.pop(0)

    # ---- Kubernetes objects ----
    def _ready(self, i):
        s = self.sim
        return s.p[i] <= .9 and s.lat[i] <= 200 and s.err[i] <= .02

    def unready(self, i):
        if self._ready(i):
            return 0
        reps = self.sim.replicas[i]
        return min(reps, max(1, round(reps * min(1.0, (self.sim.p[i] - .85) / .5))))

    def snapshot(self):
        reps = list(self.sim.replicas)
        self.timeline.append({"tick": self.tick, "replicas": reps,
                              "ready": [r - self.unready(i) for i, r in enumerate(reps)],
                              "restarted": sorted(self.restarted)})

    def deployment(self, i):
        t, sim = self.topo, self.sim
        name, ns, reps = t.ids[i], NAMESPACE[t.kinds[i]], sim.replicas[i]
        deps = ",".join(f"{NAMESPACE[t.kinds[d]]}/{t.ids[d]}" for d in t.deps[i])
        ready = reps - self.unready(i)
        tmpl_ann = {"kubectl.kubernetes.io/restartedAt": self.restarted[i]} if i in self.restarted else {}
        return {"apiVersion": "apps/v1", "kind": "Deployment",
                "metadata": {"name": name, "namespace": ns, "uid": _hash(f"uid{name}", 32), "generation": 1 + (i in self.restarted),
                             "labels": {"app": name, "aros.io/tier": t.kinds[i]},
                             "annotations": {"aros.io/depends-on": deps}},
                "spec": {"replicas": reps, "selector": {"matchLabels": {"app": name}},
                         "template": {"metadata": {"labels": {"app": name}, "annotations": tmpl_ann}}},
                "status": {"replicas": reps, "readyReplicas": ready, "availableReplicas": ready,
                           "unavailableReplicas": reps - ready}}

    def pods(self, i):
        t, name = self.topo, self.topo.ids[i]
        rs = _hash(f"{name}{self.restarted.get(i, '')}")
        out, bad = [], self.unready(i)
        for r in range(self.sim.replicas[i]):
            ready = r >= bad
            out.append({"apiVersion": "v1", "kind": "Pod",
                        "metadata": {"name": f"{name}-{rs}-{_hash(f'{name}{r}', 5)}", "namespace": NAMESPACE[t.kinds[i]],
                                     "labels": {"app": name, "pod-template-hash": rs},
                                     "ownerReferences": [{"kind": "ReplicaSet", "name": f"{name}-{rs}"}]},
                        "spec": {"nodeName": self.node_names[(i + r) % len(self.node_names)]},
                        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True" if ready else "False"}]}})
        return out

    def service(self, i):
        name, ns = self.topo.ids[i], NAMESPACE[self.topo.kinds[i]]
        return {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name, "namespace": ns},
                "spec": {"selector": {"app": name}, "ports": [{"port": 8080}]}}

    def in_ns(self, ns):
        return [i for i, k in enumerate(self.topo.kinds) if NAMESPACE[k] == ns]

    def list(self, kind, ns=None):
        if kind == "nodes":
            items = [{"apiVersion": "v1", "kind": "Node", "metadata": {"name": n, "labels": {"pool": "a"}},
                      "status": {"conditions": [{"type": "Ready", "status": "True"}]}} for n in self.node_names]
            return {"apiVersion": "v1", "kind": "NodeList", "items": items}
        idx = self.in_ns(ns)
        if kind == "deployments":
            return {"apiVersion": "apps/v1", "kind": "DeploymentList", "items": [self.deployment(i) for i in idx]}
        if kind == "pods":
            return {"apiVersion": "v1", "kind": "PodList", "items": [p for i in idx for p in self.pods(i)]}
        return {"apiVersion": "v1", "kind": "ServiceList", "items": [self.service(i) for i in idx]}

    def scale(self, i, replicas=None, key=None):
        if replicas is not None:
            if key and key in self.applied_keys:
                return self.applied_keys[key]
            cur = self.sim.replicas[i]
            if replicas > cur:
                self.sim.replicas[i] = replicas - 1
                self.sim.apply(i, "scale_worker", self.tick, key or f"scale:{self.tick}:{i}")
            else:
                self.sim.replicas[i] = max(1, replicas)
            self.stats["writes"] += 1
        name, ns = self.topo.ids[i], NAMESPACE[self.topo.kinds[i]]
        body = {"apiVersion": "autoscaling/v1", "kind": "Scale", "metadata": {"name": name, "namespace": ns},
                "spec": {"replicas": self.sim.replicas[i]}, "status": {"replicas": self.sim.replicas[i], "selector": f"app={name}"}}
        if key:
            self.applied_keys[key] = body
        return body

    def restart(self, i, stamp, key=None):
        if key and key in self.applied_keys:
            return self.applied_keys[key]
        self.restarted[i] = stamp
        self.sim.apply(i, "restart_worker", self.tick, key or f"restart:{self.tick}:{i}")
        self.stats["writes"] += 1
        body = self.deployment(i)
        if key:
            self.applied_keys[key] = body
        return body

    # ---- Prometheus ----
    def query(self, expr):
        m = _QUERY.match(expr)
        if not m or m.group(2) not in METRICS:
            return None
        agg, metric, sel = m.groups()
        labels = dict(_LABEL.findall(sel or ""))
        s, t = self.sim, self.topo
        src = {"aros_pressure_ratio": s.p, "aros_request_latency_ms": s.lat, "aros_error_ratio": s.err,
               "aros_queue_depth": s.queue, "aros_memory_mb": s.mem}[metric]
        ts = round(self.created + self.tick * 15, 3)
        result = []
        for i in range(t.n):
            ns, name = NAMESPACE[t.kinds[i]], t.ids[i]
            if labels.get("namespace", ns) != ns or labels.get("deployment", name) != name:
                continue
            reps = s.replicas[i]
            vals = [src[i] * (1 + ((r * 7 + i) % 5 - 2) * .004) for r in range(reps)]
            base = {"deployment": name, "namespace": ns, "aros_resource_id": name}
            if agg:
                v = {"avg": sum(vals) / reps, "max": max(vals), "min": min(vals), "sum": sum(vals)}[agg]
                result.append({"metric": base, "value": [ts, repr(float(v))]})
            else:
                for r, v in enumerate(vals):
                    result.append({"metric": {"__name__": metric, **base, "pod": f"{name}-{r}"}, "value": [ts, repr(float(v))]})
        return {"status": "success", "data": {"resultType": "vector", "result": result}}

    def summary(self):
        t = self.topo
        return {"id": self.id, "tick": self.tick, "stats": self.stats, "nodes": len(self.node_names),
                "namespaces": {ns: len(self.in_ns(ns)) for ns in NAMESPACE.values()},
                "deployments": [{"name": t.ids[i], "namespace": NAMESPACE[t.kinds[i]], "tier": t.kinds[i],
                                 "replicas": self.sim.replicas[i], "ready": self.deployment(i)["status"]["readyReplicas"],
                                 "restarted_at": self.restarted.get(i), "depends_on": [t.ids[d] for d in t.deps[i]]}
                                for i in range(t.n)],
                "log": self.log[-400:], "timeline": self.timeline}


class ClusterStore:
    def __init__(self, keep=8):
        self._c = OrderedDict()
        self.keep = keep

    def create(self, topo, sim):
        c = MockCluster(topo, sim)
        self._c[c.id] = c
        while len(self._c) > self.keep:
            self._c.popitem(last=False)
        return c

    def get(self, cid):
        return self._c.get(cid)

    def list(self):
        return [{"id": c.id, "deployments": c.topo.n, "requests": c.stats["requests"], "writes": c.stats["writes"],
                 "family": c.sim.family, "created": c.created} for c in reversed(self._c.values())]


CLUSTERS = ClusterStore()


def _status(code, reason, msg):
    return code, {"kind": "Status", "apiVersion": "v1", "status": "Failure", "reason": reason, "message": msg, "code": code}


_DEP = re.compile(r"^k8s/apis/apps/v1/namespaces/([^/]+)/deployments(?:/([^/]+))?(/scale)?$")
_CORE = re.compile(r"^k8s/api/v1/namespaces/([^/]+)/(pods|services)$")


def handle(cluster, method, path, params, body, token, read_token, write_token, key=None):
    """Route one mock API call; returns (status_code, json_body)."""
    if token not in (read_token, write_token):
        return _status(401, "Unauthorized", "missing or invalid bearer token")
    if method != "GET" and token != write_token:
        cluster.stats["denied"] += 1
        return _status(403, "Forbidden", f"token is read-only: cannot {method.lower()} {path}")
    if path == "prom/api/v1/query":
        if method != "GET":
            return _status(405, "MethodNotAllowed", "query is GET only")
        res = cluster.query(params.get("query", ""))
        if res is None:
            return 400, {"status": "error", "errorType": "bad_data", "error": f"unsupported query: {params.get('query')}"}
        return 200, res
    if path == "k8s/api/v1/nodes":
        return 200, cluster.list("nodes")
    m = _CORE.match(path)
    if m and method == "GET":
        return 200, cluster.list(m.group(2), m.group(1))
    m = _DEP.match(path)
    if not m:
        return _status(404, "NotFound", f"the server could not find the requested resource: {path}")
    ns, name, scale = m.groups()
    if name is None:
        return (200, cluster.list("deployments", ns)) if method == "GET" else _status(405, "MethodNotAllowed", "list is GET only")
    i = cluster.index.get((ns, name))
    if i is None:
        return _status(404, "NotFound", f'deployments.apps "{name}" not found')
    if scale:
        if method == "GET":
            return 200, cluster.scale(i)
        reps = (body or {}).get("spec", {}).get("replicas")
        if not isinstance(reps, int) or not 1 <= reps <= 50:
            return _status(422, "Invalid", "spec.replicas must be an integer in [1, 50]")
        return 200, cluster.scale(i, reps, key)
    if method == "GET":
        return 200, cluster.deployment(i)
    stamp = (body or {}).get("spec", {}).get("template", {}).get("metadata", {}).get("annotations", {}).get("kubectl.kubernetes.io/restartedAt")
    if not stamp:
        return _status(422, "Invalid", "only rollout-restart patches (restartedAt annotation) are supported")
    return 200, cluster.restart(i, stamp, key)
