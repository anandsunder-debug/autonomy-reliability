"""Connector manifests, validation and registry (mirrors AROS v0.15 extension contract)."""
from dataclasses import dataclass, field
import random

CONNECTOR_API_VERSION = "1.0"
CAPABILITIES = {"discovery", "telemetry", "topology", "actions", "verification", "planning"}
CAPABILITY_METHODS = {"telemetry": "collect", "actions": "execute", "verification": "verify",
                      "planning": "plan", "topology": "dependencies", "discovery": "discover"}
ACTIONS = ("scale_worker", "restart_worker", "shed_ingress_load", "shed_database_load",
           "shift_cache_traffic", "reroute_path")
CATEGORIES = ("telemetry", "actuator", "planner", "verifier")


class ExtensionLoadError(RuntimeError):
    pass


@dataclass(frozen=True)
class Manifest:
    name: str
    version: str
    category: str
    capabilities: frozenset
    description: str = ""
    api_version: str = CONNECTOR_API_VERSION
    source: str = "builtin"
    params: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.name.strip() or not self.version.strip():
            raise ValueError("connector name and version are required")
        if self.api_version != CONNECTOR_API_VERSION:
            raise ValueError(f"unsupported connector API version: {self.api_version}")
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category: {self.category}")
        unknown = set(self.capabilities) - CAPABILITIES
        if unknown:
            raise ValueError(f"unknown connector capabilities: {sorted(unknown)}")

    def as_dict(self):
        return {"name": self.name, "version": self.version, "category": self.category,
                "capabilities": sorted(self.capabilities), "description": self.description,
                "api_version": self.api_version, "source": self.source, "params": self.params}


class TelemetryConnector:
    """Transforms simulator truth into contracted telemetry: noise, drops, scrape lag."""
    def __init__(self, manifest):
        self.manifest = manifest
        self.noise = float(manifest.params.get("noise", .01))
        self.drop_rate = float(manifest.params.get("drop_rate", 0))
        self.lag = int(manifest.params.get("lag", 0))

    def discover(self, topo):
        return [{"id": i, "kind": k} for i, k in zip(topo.ids, topo.kinds)]

    def dependencies(self, topo):
        return topo.edges

    def collect(self, history, tick, seed):
        rng = random.Random(seed * 104729 + tick)
        idx = max(0, len(history) - 1 - self.lag)
        p, lat, err, queue, mem = history[idx]
        out, r, n, drop = [], rng.random, self.noise * 1.7, self.drop_rate
        for i in range(len(p)):
            if drop and r() < drop:
                out.append(None)
                continue
            u = (r() * 2 - 1) * n
            out.append((max(0.0, p[i] + u), max(1.0, lat[i] * (1 + u)),
                        max(0.0, err[i] + u * .05), queue[i], mem[i]))
        return out


class ActuatorConnector:
    def __init__(self, manifest):
        self.manifest = manifest
        self.supported = frozenset(manifest.params.get("supported_actions", []))
        self.failure_rate = float(manifest.params.get("failure_rate", 0))

    def supports(self, action):
        return action in self.supported

    def execute(self, action, idempotency_key, seed, **_):
        rng = random.Random(f"{seed}:{idempotency_key}")
        status = "failed" if rng.random() < self.failure_rate else "executed"
        return {"action_id": idempotency_key, "actuator": self.manifest.name, "status": status}


class PlannerPlugin:
    def __init__(self, manifest):
        self.manifest = manifest
        self.strategy = manifest.params["strategy"]

    def plan(self):  # concrete strategy instantiated by engine
        return self.strategy

    def dependencies(self, topo):
        return topo.edges


class VerifierPlugin:
    def __init__(self, manifest):
        self.manifest = manifest

    def verify(self):
        return "independent_ground_truth"


FACTORY = {"telemetry": TelemetryConnector, "actuator": ActuatorConnector,
           "planner": PlannerPlugin, "verifier": VerifierPlugin}

BUILTINS = [
    Manifest("synthetic-prometheus", "1.2.0", "telemetry", frozenset({"telemetry", "discovery"}),
             "Instant-vector scrape, low noise, complete coverage.", params={"noise": .01, "drop_rate": 0, "lag": 0}),
    Manifest("otel-collector-sampled", "0.9.1", "telemetry", frozenset({"telemetry"}),
             "OTLP stream with sampling — moderate noise, 5% dropped series.", params={"noise": .03, "drop_rate": .05, "lag": 0}),
    Manifest("lagged-scrape-exporter", "2.0.3", "telemetry", frozenset({"telemetry"}),
             "Scrape that reports one tick late — the agent sees the past.", params={"noise": .01, "drop_rate": 0, "lag": 1}),
    Manifest("lossy-edge-agent", "0.4.0", "telemetry", frozenset({"telemetry", "topology"}),
             "Edge agent over flaky links — high noise, 20% of nodes missing per tick.", params={"noise": .04, "drop_rate": .2, "lag": 0}),
    Manifest("k8s-prometheus-adapter", "0.13.1", "telemetry", frozenset({"discovery", "topology", "telemetry"}),
             "Real HTTP adapter against the mock cluster: Kubernetes REST discovery + Prometheus instant-vector queries. Read-only token.",
             params={"driver": "k8s", "max_deployments": 1000}),
    Manifest("k8s-api-actuator", "0.1.0", "actuator", frozenset({"actions"}),
             "Writes to the mock cluster only via the Deployment scale subresource and rollout-restart patches. Operator token.",
             params={"driver": "k8s", "supported_actions": ["scale_worker", "restart_worker"], "failure_rate": 0}),
    Manifest("sim-k8s-operator", "1.5.0", "actuator", frozenset({"actions"}),
             "Simulated Kubernetes operator: replica scaling, rollout restarts, ingress shedding.",
             params={"supported_actions": ["scale_worker", "restart_worker", "shed_ingress_load"], "failure_rate": 0}),
    Manifest("sim-service-mesh", "1.1.0", "actuator", frozenset({"actions"}),
             "Simulated mesh: reroute network paths, shift cache traffic, shed ingress.",
             params={"supported_actions": ["reroute_path", "shift_cache_traffic", "shed_ingress_load"], "failure_rate": 0}),
    Manifest("sim-db-governor", "0.8.0", "actuator", frozenset({"actions"}),
             "Simulated database governor: connection-pool load shedding.",
             params={"supported_actions": ["shed_database_load"], "failure_rate": 0}),
    Manifest("flaky-legacy-runbook", "0.1.0", "actuator", frozenset({"actions"}),
             "Legacy runbook executor: supports everything, fails 40% of the time.",
             params={"supported_actions": list(ACTIONS), "failure_rate": .4}),
    Manifest("aros-structural", "2.0.0", "planner", frozenset({"planning", "topology"}),
             "Bitset-reachability root-cause ranking, upstream-victim penalty, trend prediction.",
             params={"strategy": "structural"}),
    Manifest("fixed-threshold", "1.0.0", "planner", frozenset({"planning"}),
             "Baseline: act on the highest-latency node once latency >= 300ms. No graph reasoning.",
             params={"strategy": "fixed_threshold"}),
    Manifest("random-intervention", "1.0.0", "planner", frozenset({"planning"}),
             "Baseline: one random hot node at a random tick after injection.", params={"strategy": "random"}),
    Manifest("no-action", "1.0.0", "planner", frozenset({"planning"}),
             "Baseline: never intervenes.", params={"strategy": "none"}),
    Manifest("independent-ground-truth-verifier", "1.0.0", "verifier", frozenset({"verification"}),
             "Reads simulator ground truth only; confirms receipts and sustained recovery.", params={}),
]


class _FakeEntryPoint:
    """Stand-in for an installed importlib entry point in the 'aros.connectors' group."""
    def __init__(self, name, factory):
        self.name, self._factory = name, factory

    def load(self):
        return self._factory


class _NoCollect:
    manifest = Manifest("broken-exporter", "0.0.1", "telemetry", frozenset({"telemetry"}), source="extension")


def _future_api():
    return Manifest("future-api-connector", "3.0.0", "telemetry", frozenset({"telemetry"}), api_version="2.0")


INSTALLED_EXTENSIONS = [
    _FakeEntryPoint("vendor-apm-bridge", lambda: TelemetryConnector(Manifest(
        "vendor-apm-bridge", "1.0.0", "telemetry", frozenset({"telemetry"}),
        "Third-party APM bridge shipped as a separate package.", source="extension",
        params={"noise": .02, "drop_rate": .02, "lag": 0}))),
    _FakeEntryPoint("community-chaos-actuator", lambda: ActuatorConnector(Manifest(
        "community-chaos-actuator", "0.3.0", "actuator", frozenset({"actions"}), source="extension",
        params={"supported_actions": list(ACTIONS), "failure_rate": .5}))),
    _FakeEntryPoint("broken-exporter", lambda: _NoCollect()),
    _FakeEntryPoint("future-api-connector", lambda: TelemetryConnector(_future_api())),
]
ALLOWLIST = {"vendor-apm-bridge", "broken-exporter", "future-api-connector"}


def validate_connector(obj):
    manifest = getattr(obj, "manifest", None)
    if not isinstance(manifest, Manifest):
        raise ExtensionLoadError("factory result must expose Manifest as .manifest")
    for cap in manifest.capabilities:
        method = CAPABILITY_METHODS[cap]
        if not callable(getattr(obj, method, None)):
            raise ExtensionLoadError(f"connector {manifest.name!r} declares {cap!r} but lacks {method}()")
    return manifest


class Registry:
    def __init__(self):
        self._items = {}
        self.load_report = []

    def register(self, obj):
        manifest = validate_connector(obj)
        if manifest.name in self._items:
            raise ValueError(f"connector already registered: {manifest.name}")
        self._items[manifest.name] = obj

    def get(self, name, category):
        obj = self._items.get(name)
        if obj is None or obj.manifest.category != category:
            raise KeyError(f"{category} connector not registered: {name}")
        return obj

    def manifests(self):
        return [self._items[k].manifest for k in sorted(self._items)]

    def load_extensions(self):
        for point in sorted(INSTALLED_EXTENSIONS, key=lambda p: p.name):
            entry = {"name": point.name, "group": "aros.connectors"}
            if point.name not in ALLOWLIST:
                entry.update(status="skipped", reason="installed but not allowlisted by host")
            else:
                try:
                    obj = point.load()()
                    if obj.manifest.name != point.name:
                        raise ExtensionLoadError("entry-point name does not match manifest")
                    self.register(obj)
                    entry.update(status="loaded", reason="manifest and capability methods validated")
                except Exception as exc:
                    entry.update(status="rejected", reason=f"{type(exc).__name__}: {exc}")
            self.load_report.append(entry)


def manifest_from_custom(doc):
    category = doc["category"]
    caps = {"telemetry"} if category == "telemetry" else {"actions"}
    if category == "telemetry":
        params = {"noise": float(doc["noise"]), "drop_rate": float(doc["drop_rate"]), "lag": int(doc["lag"])}
    else:
        bad = set(doc["supported_actions"]) - set(ACTIONS)
        if bad or not doc["supported_actions"]:
            raise ValueError(f"unsupported actions: {sorted(bad) or 'none selected'}")
        params = {"supported_actions": sorted(doc["supported_actions"]), "failure_rate": float(doc["failure_rate"])}
    return Manifest(doc["name"], doc.get("version", "0.1.0"), category, frozenset(caps),
                    doc.get("description", ""), source="custom", params=params)


def _factory(m):
    if m.params.get("driver") == "k8s":
        from .k8s_adapter import KubernetesPrometheusTelemetry, KubernetesActuator
        return KubernetesPrometheusTelemetry(m) if m.category == "telemetry" else KubernetesActuator(m)
    return FACTORY[m.category](m)


def build_registry(custom_docs=()):
    reg = Registry()
    for m in BUILTINS:
        reg.register(_factory(m))
    reg.load_extensions()
    for doc in custom_docs:
        try:
            reg.register(FACTORY[doc["category"]](manifest_from_custom(doc)))
        except Exception as exc:
            reg.load_report.append({"name": doc.get("name"), "group": "custom", "status": "rejected", "reason": str(exc)})
    return reg
