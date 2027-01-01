# AROS Playground — Autonomous Reliability OS, scaled up

A testing playground for the [AROS](https://github.com/anandsunder-debug/aros-autonomous-reliability) concept: a simulation-first, deterministic reliability loop.

```
accept topology → observe telemetry → assess → plan → policy gate → dispatch → independently verify → persist evidence
```

Live app: https://autonomy-reliability.emergent.host

> Everything here is **synthetic**. There are no real servers, no real Kubernetes cluster and no production actions. The Kubernetes and Prometheus APIs on the *K8s Mock* page are **mocks** served by the app's own backend.

---

## Quick start (2 minutes)

1. Open **Playground**. A default episode runs on its own.
2. Press **Play** on the scrubber under the graph and watch the incident unfold tick by tick.
3. Read the verdict in the **Independent verifier** card, then click **Reveal hidden fault origin** to check whether AROS found the real root cause.
4. Change **Planner** to `no-action` and press **Run episode**. The same fault now becomes an outage (`UNRESOLVED`).
5. Open **K8s Mock** and press **Run on mock cluster**. Watch the pods change tick by tick.

---

## Pages

### 1. Playground (`/`)

**Left panel: configure an episode**

| Setting | What it does |
|---|---|
| Topology size | 10–2,000 services in 5 tiers: network → api → worker → cache → database |
| Seed | Same seed and settings give exactly the same run. The shuffle button picks a random seed |
| Fault family | See the table below |
| Severity | How hard the fault grows (0.3–1.5) |
| Episode ticks | 10–60 steps |
| Planner | `aros-structural` (graph-aware, predictive), `fixed-threshold` (waits for latency ≥ 300 ms), `random-intervention`, `no-action` |
| Telemetry connector | Where the agent's data comes from: clean, noisy, lagged, lossy, or the Kubernetes/Prometheus adapter |
| Actuator connectors | Which plugins may carry out actions. `flaky-legacy-runbook` fails 40% of the time |
| Policy gate | Observe-only vs simulation mode, action allowlist, action budget, max actions per tick, minimum pressure to act, minimum confidence margin |

**Fault families**

| Fault | Behaviour | Correct fix |
|---|---|---|
| Worker saturation | Queue grows with a visible ramp-up, spreads to APIs | `scale_worker` |
| Database slowdown cascade | Database degrades and drags dependents down | `shed_database_load` |
| Network partition | Sudden packet loss, no warning signs | `reroute_path` |
| Cache stampede | Cache collapses and pushes load up onto its database (hard to attribute) | `shift_cache_traffic` |
| Memory leak | Slow leak; scaling only buys time | `restart_worker` |
| Multi-fault | Worker saturation plus a database slowdown in another region | both |
| Healthy control | No fault. Any action counts as a false intervention | none |

**Centre: watch it happen**
- **Topology graph**: nodes are coloured by pressure (green < 0.6, amber < 0.9, red ≥ 0.9). Blue ring = current top hypothesis, purple ring = actioned, dashed red ring = hidden origin (after you reveal it).
- **Agent view / Ground truth** toggle: what the agent sees through its telemetry connector (with noise and dropped series) vs what is really happening.
- **Scrubber**: play, pause, step, reset, 1×/2×/4× speed. The red mark is when the fault is injected.
- **Charts**: fleet health %, mean latency and peak pressure over time.

**Right: evidence**
- **Lifecycle**: time in milliseconds for each phase on the current tick.
- **Independent verifier**: judged from simulator ground truth, never from the agent's claims.
  - Outcomes: `PREVENTED_BEFORE_IMPACT`, `RECOVERED`, `UNRESOLVED`, `CLEAN_NO_ACTION`, `FALSE_INTERVENTION`
  - Metrics: prediction lead, misdirected actions, missing receipts, degraded node-ticks, ledger integrity
- **Policy gate decisions**: `DISPATCHED`, `ABSTAIN` or `GATE_BLOCKED`, each with its reason. Click a row to jump to that tick.
- **Evidence ledger**: SHA-256 hash-linked events (each event includes the previous event's hash). The head hash fingerprints the whole run.

Pressing **Run episode** saves the run to *Ledger & Runs*. The automatic first run is not saved.

### 2. Connectors (`/plugins`)
- Every stage is a plugin with a versioned manifest (api 1.0) and declared capabilities.
- The **extension load report** shows how the host treats plugin packages: one loaded, one rejected for missing `collect()`, one rejected for an unsupported API version, one skipped because it is not allowlisted.
- **Register a declarative connector**:
  - Telemetry sources take noise, drop rate and lag.
  - Actuators take a list of supported actions and a failure rate.
  - No code is executed. The manifest is validated, then the plugin appears in the Playground selectors.

### 3. K8s Mock (`/cluster`)
- The backend serves Kubernetes REST and Prometheus HTTP in their real formats:
  - Deployments, Pods, Services and Nodes across the namespaces `edge`, `frontend`, `workers`, `cache` and `data`
  - Dependencies declared in the `aros.io/depends-on` annotation
- `k8s-prometheus-adapter` discovers and reads over real HTTP with a **read-only token**.
- `k8s-api-actuator` writes only through the Deployment **scale subresource** and **rollout-restart** patches, using an operator token and idempotency keys.
- **Run on mock cluster**: pick a fault, a size (25–1,000 deployments) and a responder.
- **Live cluster timeline**: a pod grid (green = ready, red = not ready, purple = added by scale-up), Kubernetes-style events per tick, and the deployments table as of the selected tick.
- **API request log**: every call by tick. Tick *writes only* to see just the changes.
- **API console**: send GET requests (for example `k8s/api/v1/nodes` or a Prometheus query) and see the raw JSON.
- **Try writing with the telemetry token**: proves the read-only token is refused (401 with no token, 403 with the read-only one).
- Mock clusters are kept in memory (the last 8) and are cleared when the backend restarts.

### 4. Scale Matrix (`/scale`)
Live server-side benchmark at 25 to 2,000 services:
- Root-cause ranking: the original v0.9 algorithm vs the scaled bitset ranker (about 10,000× faster at 2,000 services).
- Full-cycle mean and p95 time, and throughput in node-cycles per second.

Timings come from a single Python process on a synthetic workload. They are not production benchmarks.

### 5. Ledger & Runs (`/runs`)
- Saved runs store only their configuration and ledger head hash.
- **Replay & check** re-runs the episode and confirms the hash is `IDENTICAL`, which proves determinism.
- The open icon loads the replay in the Playground.

---

## Optional neural research sidecar

The `backend/requirements-neural.txt` environment enables an isolated neural telemetry experiment. It trains on agent-visible synthetic Playground episodes only; neural outputs do not feed the planner, policy gate, actuators or independent verifier. See [`docs/neural-playground-integration.md`](docs/neural-playground-integration.md) for the API, feature mapping, setup and evidence limitations.

## Suggested experiments

| Try | Expect |
|---|---|
| `database_slowdown`, `aros-structural` vs `fixed-threshold` vs `no-action` | Prevented vs recovered after damage vs unresolved |
| `memory_leak` with `fixed-threshold` | Misdirected action: it scales instead of restarting |
| `cache_stampede` with `lossy-edge-agent` telemetry | Attribution gets harder; watch for misdirected actions |
| Gate mode → Observe-only | Every decision is `ABSTAIN (observe_only_mode)`; nothing is dispatched |
| Untick `shed_database_load` in the allowlist | `GATE_BLOCKED (action_not_allowlisted)` |
| Only `flaky-legacy-runbook` enabled | Failed receipts; the verifier doesn't count a failed action as a fix |
| `healthy_control` with `random-intervention` | `FALSE_INTERVENTION` |
| Size 2000, then Scale Matrix | Check cycle time stays within a few milliseconds |

---

## API (all under `/api`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/catalog` | Fault families, actions, plugins, defaults |
| POST | `/episodes/run` | Run an episode (JSON config as in the Playground; `save: true` stores it) |
| GET | `/runs` · `/runs/{id}` | Saved runs |
| POST | `/runs/{id}/replay` | Re-run and compare ledger heads |
| GET / POST / DELETE | `/plugins` · `/plugins/{id}` | Registry, load report, custom connectors |
| POST | `/scale/benchmark` | `{ "sizes": [25, 100, 500] }` |
| GET | `/neural/status` | Optional PyTorch / AROS Neural dependency status |
| POST | `/neural/experiment` | Synthetic-only masked reconstruction and next-step research experiment |
| GET | `/mock-clusters` · `/mock-clusters/{cid}` | Mock clusters, summary and timeline |
| GET | `/mock-clusters/{cid}/console?path=…` | Read-only console |
| POST | `/mock-clusters/{cid}/rbac-check` | Token enforcement demo |
| GET / PATCH | `/mock/{cid}/k8s/...` · `/mock/{cid}/prom/api/v1/query` | Mock Kubernetes and Prometheus (bearer token required) |

Example:
```bash
curl -X POST "$URL/api/episodes/run" -H 'Content-Type: application/json' \
  -d '{"size":500,"fault_family":"memory_leak","planner":"aros-structural","telemetry":"otel-collector-sampled"}'
```

---

## Project layout

```
backend/
  server.py              FastAPI routes
  aros/topology.py       seeded 5-tier dependency graph + bitset reachability
  aros/simulation.py     ground-truth fleet simulator, 7 fault families
  aros/planners.py       structural / fixed / random / no-action planners, legacy v0.9 ranker
  aros/engine.py         lifecycle loop, policy gate, independent verifier, hash-linked ledger
  aros/plugins.py        manifest contract, registry, built-in & declarative plugins
  aros/mockcluster.py    mock Kubernetes + Prometheus backed by the simulator
  aros/k8s_adapter.py    HTTP telemetry adapter and Kubernetes actuator
  aros/bench.py          scale benchmark
frontend/src/pages/      Playground, Plugins, Cluster, Scale, Runs
```

## Limits and honesty notes
- The evidence is synthetic. It does not show production reliability or compatibility with any vendor.
- The agent and verifier are separated in code, not isolated as processes.
- The mock cluster supports up to 1,000 deployments; dependencies come from declared annotations.
- Runs saved before an engine change may no longer replay identically, because the engine itself changed.
