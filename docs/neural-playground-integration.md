# AROS Neural Playground integration

## Purpose and boundary

The Playground now exports the agent-visible telemetry from each synthetic episode to an optional neural research sidecar. The neural sidecar is deliberately outside the deterministic control loop:

`telemetry → neural representation → masked reconstruction / next-step research metrics`

The production-shaped simulation loop remains:

`observe → deterministic planner → policy gate → simulation actuator → independent verifier → hash-linked ledger`

Neural results are not read by the planner, gate, actuator, verifier, or ledger. The integration does not add a neural planner or permit neural dispatch.

## Installation

The normal Playground dependencies remain unchanged. To enable the optional experiment endpoints in a research environment:

```bash
pip install -r backend/requirements-neural.txt
```

This installs the AROS Neural Phase 1 core at reviewed commit
`98a201ece06161ad64d8dc8467a84a4e661fb05b` and its optional PyTorch dependency.
A deployment without these dependencies continues to serve the baseline Playground.

## API

- `GET /api/neural/status`: reports whether PyTorch and the pinned AROS Neural core are importable.
- `POST /api/neural/experiment`: creates independent synthetic episodes and trains a small research baseline.

Example request:

```json
{
  "episodes": 8,
  "size": 24,
  "ticks": 20,
  "epochs": 5,
  "seed": 20270101
}
```

The endpoint uses `no-action`, `observe_only`, and no actuators when collecting training episodes. It uses a deterministic episode-level train/validation split. The training objective combines masked telemetry reconstruction and one-step-ahead feature prediction from the causal latent state.

Bounds: 4–16 episodes, 10–80 nodes, 12–40 ticks and 1–30 epochs.

## Feature adapter

The Playground telemetry connector currently exposes pressure, latency, error rate, queue and memory. The adapter creates six explicitly named features:

1. `pressure_ratio`
2. `latency_ratio` (latency divided by 2,000 ms, capped at 2)
3. `error_rate`
4. `queue_ratio` (queue divided by 180, capped at 2)
5. `memory_ratio` (memory divided by 1,024, capped at 2)
6. `pressure_delta` (change from the previous observed pressure)

These are Playground-specific normalized features, not a claim that pressure is CPU utilization or that the adapter implements the distinct six-feature Phase 1 corpus schema. Missing telemetry remains explicitly masked. The supplied topology is preserved with the Phase 1 convention `A[source,target] = 1`.

## Evidence and limitations

All generated samples and metrics are labelled `synthetic_simulator_only`. The validation split is by episode, but all episodes come from the same simulator family. The linear decoder and prediction head are baseline research heads, not calibrated forecasts. A lower validation loss is not evidence of production reliability, root-cause accuracy, safety, or a Lyapunov certificate.

No neural output can change an episode decision. Deterministic policy gating and independent ground-truth verification remain authoritative.
