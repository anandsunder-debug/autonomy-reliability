# AROS Scaled Testing Playground — PRD

## Original problem statement
"https://github.com/anandsunder-debug/aros-autonomous-reliability scale this up and show a testing playground for this concept"
User choices: Large service topologies; Many fault types; Multi-step live episodes; No AI (deterministic); Open, no login; "demonstrate pluggability and performance at scale".

## Architecture
- Backend FastAPI + MongoDB. Engine package `/app/backend/aros/`:
  - topology.py: seeded 5-tier DAG generator (network/api/worker/cache/database), 10–5000 nodes, bitset reachability
  - simulation.py: ground-truth fleet simulator, 7 fault families (worker_saturation, database_slowdown, network_partition, cache_stampede, memory_leak, multi_fault, healthy_control)
  - plugins.py: manifest contract (api 1.0), validation, registry, built-in telemetry/actuator/planner/verifier plugins, simulated entry-point extension loading (allowlist, rejects), declarative custom plugins
  - planners.py: aros-structural (bitset ranking + upstream-victim penalty + trend prediction), fixed-threshold, random, no-action; legacy v0.9 ranker port for benchmarking
  - engine.py: lifecycle loop observe→assess→plan→gate→dispatch→verify→persist, policy gate, independent verifier, SHA-256 hash-linked ledger, per-phase timings
  - bench.py: scale benchmark 25–2000 nodes, legacy vs bitset
- Mongo collections: runs (config, verdict, ledger head, plugin snapshot), plugins (custom declarative)
- Frontend React pages: Playground (/), Connectors (/plugins), Scale Matrix (/scale), Ledger & Runs (/runs)

## Implemented (2027-01-01)
- Episode runs up to 2000 services × 60 ticks (~0.6s), tick-by-tick canvas replay, agent-view vs ground-truth, hidden origin reveal
- Policy gate (observe-only/simulation, allowlist, budget, per-tick, min pressure, margin), actuator routing, failing actuators
- Independent verifier outcomes: PREVENTED_BEFORE_IMPACT / RECOVERED / UNRESOLVED / CLEAN_NO_ACTION / FALSE_INTERVENTION
- Plugin registry + load report + custom connector builder (usable in playground)
- Scale benchmark: ~10,000× ranker speedup at 2000 nodes, full cycle ~5ms
- Saved runs with deterministic replay (ledger head reproduced), plugin snapshot for replay after deletion
- Tested: 35 backend pytest cases pass; frontend flows pass

## Backlog
- P1: Batch benchmark comparing all planners across hundreds of seeded scenarios with confidence intervals
- P1: Side-by-side policy comparison on the same seed
- P2: Rollback actions, run deletion/archiving, export of ledger as JSON, tick-scoped verifier view
