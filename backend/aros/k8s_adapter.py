"""Kubernetes + Prometheus HTTP adapter (telemetry/discovery read-only) and Kubernetes actuator."""
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from .topology import Topology, KIND_ORDER
from .mockcluster import NAMESPACE

QUERIES = ("avg by (deployment) (aros_pressure_ratio)", "max by (deployment) (aros_request_latency_ms)",
           "max by (deployment) (aros_error_ratio)", "max by (deployment) (aros_queue_depth)",
           "max by (deployment) (aros_memory_mb)")


class AdapterError(RuntimeError):
    pass


class HttpClient:
    def __init__(self, base, token):
        self.base, self.token = base.rstrip("/"), token
        self.calls, self.bytes, self.ms = 0, 0, 0.0

    def request(self, method, path, params=None, body=None, headers=None):
        url = f"{self.base}/{path}" + (f"?{urlencode(params)}" if params else "")
        h = {"Accept": "application/json", "Authorization": f"Bearer {self.token}", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/merge-patch+json"
        a = time.perf_counter()
        try:
            with urlopen(Request(url, data=data, headers=h, method=method), timeout=10) as r:
                raw, status = r.read(), r.status
        except HTTPError as exc:
            raw, status = exc.read(), exc.code
        except (URLError, TimeoutError, OSError) as exc:
            raise AdapterError(f"upstream request failed: {type(exc).__name__}") from exc
        self.ms += (time.perf_counter() - a) * 1000
        self.calls += 1
        self.bytes += len(raw)
        return status, json.loads(raw)


def _ctx_client(ctx, token_key):
    return HttpClient(f"{os.environ['MOCK_CLUSTER_BASE_URL']}/{ctx['cluster_id']}", os.environ[token_key])


class KubernetesPrometheusTelemetry:
    """Read-only: discovery via Kubernetes REST, telemetry via Prometheus instant vectors."""
    needs_cluster = True

    def __init__(self, manifest):
        self.manifest = manifest
        self.http = None
        self.discovery = None

    def bind(self, ctx):
        self.http = _ctx_client(ctx, "MOCK_K8S_READ_TOKEN")

    def _get(self, path, params=None):
        status, body = self.http.request("GET", path, params)
        if status != 200:
            raise AdapterError(f"GET {path} -> HTTP {status}: {body.get('message') or body.get('error')}")
        return body

    def discover(self, topo=None):
        deployments, pods, services = [], 0, 0
        for ns in dict.fromkeys(NAMESPACE.values()):
            deployments += self._get(f"k8s/apis/apps/v1/namespaces/{quote(ns)}/deployments")["items"]
            pods += len(self._get(f"k8s/api/v1/namespaces/{quote(ns)}/pods")["items"])
            services += len(self._get(f"k8s/api/v1/namespaces/{quote(ns)}/services")["items"])
        nodes = len(self._get("k8s/api/v1/nodes")["items"])
        order = {k: j for j, k in enumerate(KIND_ORDER)}
        deployments.sort(key=lambda d: (order[d["metadata"]["labels"]["aros.io/tier"]], d["metadata"]["name"]))
        idx = {f"{d['metadata']['namespace']}/{d['metadata']['name']}": i for i, d in enumerate(deployments)}
        nodes_out, edges, unresolved = [], set(), 0
        for i, d in enumerate(deployments):
            md = d["metadata"]
            nodes_out.append({"id": md["name"], "kind": md["labels"]["aros.io/tier"], "col": 0, "y": 0})
            for ref in filter(None, md.get("annotations", {}).get("aros.io/depends-on", "").split(",")):
                if ref in idx:
                    edges.add((idx[ref], i))
                else:
                    unresolved += 1
        self.ids = [d["metadata"]["name"] for d in deployments]
        self.discovery = {"deployments": len(deployments), "pods": pods, "services": services, "cluster_nodes": nodes,
                          "dependency_edges": len(edges), "unresolved_dependency_refs": unresolved,
                          "edge_source": "aros.io/depends-on annotations (declared, not inferred)"}
        return Topology(nodes_out, sorted(edges))

    def dependencies(self, topo):
        return topo.edges

    def collect(self, history, tick, seed):
        n = len(history[-1][0])
        cols = []
        for q in QUERIES:
            res = self._get("prom/api/v1/query", {"query": q})
            if res.get("status") != "success" or res["data"]["resultType"] != "vector":
                raise AdapterError("Prometheus response is not a valid instant vector")
            cols.append({s["metric"]["aros_resource_id"]: float(s["value"][1]) for s in res["data"]["result"]})
        out = []
        for i in range(n):
            rid = self.ids[i]
            if any(rid not in c for c in cols):
                out.append(None)
                continue
            out.append((cols[0][rid], cols[1][rid], cols[2][rid], int(cols[3][rid]), cols[4][rid]))
        return out


class KubernetesActuator:
    """Writes only through the Deployment scale subresource and rollout-restart patches."""
    needs_cluster = True

    def __init__(self, manifest):
        self.manifest = manifest
        self.supported = frozenset(manifest.params["supported_actions"])
        self.http = None

    def bind(self, ctx):
        self.http = _ctx_client(ctx, "MOCK_K8S_WRITE_TOKEN")

    def supports(self, action):
        return action in self.supported

    def execute(self, action, idempotency_key, seed, target=None, kind=None, tick=0):
        ns = NAMESPACE[kind]
        hdr = {"X-Aros-Idempotency-Key": idempotency_key}
        base = f"k8s/apis/apps/v1/namespaces/{ns}/deployments/{target}"
        if action == "scale_worker":
            status, cur = self.http.request("GET", f"{base}/scale")
            if status == 200:
                want = cur["spec"]["replicas"] + 1
                status, _ = self.http.request("PATCH", f"{base}/scale", body={"spec": {"replicas": want}}, headers=hdr)
            call = f"PATCH {base}/scale"
        else:
            body = {"spec": {"template": {"metadata": {"annotations": {"kubectl.kubernetes.io/restartedAt": f"aros-tick-{tick}"}}}}}
            status, _ = self.http.request("PATCH", base, body=body, headers=hdr)
            call = f"PATCH {base}"
        return {"action_id": idempotency_key, "actuator": self.manifest.name,
                "status": "executed" if status == 200 else "failed", "http_status": status, "api_call": call}
