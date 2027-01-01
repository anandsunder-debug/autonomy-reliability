"""Optional neural research sidecar for synthetic Playground episodes.

The adapter consumes agent-visible telemetry only. It has no planner, policy,
actuator, or verifier interface. PyTorch and the AROS Neural package are optional.
"""
from __future__ import annotations

from typing import Any

FEATURE_NAMES = (
    "pressure_ratio", "latency_ratio", "error_rate",
    "queue_ratio", "memory_ratio", "pressure_delta",
)
EVIDENCE_CLASS = "synthetic_simulator_only"


def episode_to_sample(result: dict[str, Any]) -> dict[str, Any]:
    """Convert one episode's agent-visible samples and explicit graph to tensors."""
    frames = result["frames"]
    n = len(result["topology"]["nodes"])
    previous = [0.0] * n
    telemetry, mask = [], []
    for frame in frames:
        row, observed = [], []
        raw = frame["neural_telemetry"]
        for i, item in enumerate(raw):
            if item is None:
                row.append([0.0] * len(FEATURE_NAMES))
                observed.append([False] * len(FEATURE_NAMES))
                continue
            pressure, latency, error, queue, memory = item
            p = float(pressure)
            row.append([
                p,
                min(float(latency) / 2000.0, 2.0),
                min(float(error), 1.0),
                min(float(queue) / 180.0, 2.0),
                min(float(memory) / 1024.0, 2.0),
                p - previous[i],
            ])
            observed.append([True] * len(FEATURE_NAMES))
            previous[i] = p
        telemetry.append(row)
        mask.append(observed)

    ids = [node["id"] for node in result["topology"]["nodes"]]
    index = {node_id: i for i, node_id in enumerate(ids)}
    adjacency = [[0.0] * n for _ in range(n)]
    for edge in result["topology"]["edges"]:
        source = edge.get("source")
        target = edge.get("target")
        if source in index and target in index:
            adjacency[index[source]][index[target]] = 1.0
    return {"telemetry": telemetry, "mask": mask, "adjacency": adjacency}


def train_experiment(samples: list[dict[str, Any]], epochs: int = 5,
                     seed: int = 20270101) -> dict[str, Any]:
    """Train masked reconstruction + next-step prediction, split by episode."""
    try:
        import torch
        from torch import nn
        from aros_mvp.neural.telemetry_encoder import NeuralTelemetryEncoder
    except ImportError as exc:
        raise RuntimeError(
            "Neural research dependencies are not installed. Install backend/requirements-neural.txt."
        ) from exc

    if len(samples) < 4:
        raise ValueError("at least 4 independent episodes are required")
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    x = torch.tensor([s["telemetry"] for s in samples], dtype=torch.float32)
    mask = torch.tensor([s["mask"] for s in samples], dtype=torch.bool)
    adjacency = torch.tensor([s["adjacency"] for s in samples], dtype=torch.float32)
    if x.ndim != 4 or x.shape[-1] != len(FEATURE_NAMES):
        raise ValueError("invalid telemetry tensor shape")
    if not torch.isfinite(x).all() or not torch.isfinite(adjacency).all():
        raise ValueError("non-finite telemetry or adjacency")

    split = max(2, min(len(samples) - 1, int(len(samples) * 0.75)))
    train_x, val_x = x[:split], x[split:]
    train_mask, val_mask = mask[:split], mask[split:]
    train_adj, val_adj = adjacency[:split], adjacency[split:]

    encoder = NeuralTelemetryEncoder(feature_dim=len(FEATURE_NAMES), hidden_dim=48, output_dim=24)
    decoder = nn.Linear(24, len(FEATURE_NAMES))
    next_head = nn.Linear(24, len(FEATURE_NAMES))
    optimizer = torch.optim.Adam(
        list(encoder.parameters()) + list(decoder.parameters()) + list(next_head.parameters()),
        lr=1e-3,
    )

    def losses(values, observed, graph, training):
        # Hide a deterministic subset of observed cells for masked reconstruction.
        pattern = (torch.arange(values.numel()).reshape(values.shape) % 7 == 0)
        held = observed & pattern
        input_mask = observed & ~held
        visible = torch.where(input_mask, values, torch.zeros_like(values))
        latent = encoder(visible, graph, input_mask)
        reconstructed = decoder(latent)
        rec_mask = held if held.any() else observed
        rec = ((reconstructed - values).square() * rec_mask).sum() / rec_mask.sum().clamp_min(1)
        if values.shape[1] > 1:
            predicted = next_head(latent[:, :-1])
            target_mask = observed[:, 1:]
            nxt = ((predicted - values[:, 1:]).square() * target_mask).sum() / target_mask.sum().clamp_min(1)
        else:
            nxt = rec * 0
        return rec + nxt, rec, nxt

    history = []
    for epoch in range(epochs):
        encoder.train(); decoder.train(); next_head.train()
        optimizer.zero_grad()
        total, rec, nxt = losses(train_x, train_mask, train_adj, True)
        total.backward()
        torch.nn.utils.clip_grad_norm_(
            list(encoder.parameters()) + list(decoder.parameters()) + list(next_head.parameters()), 1.0
        )
        optimizer.step()

        encoder.eval(); decoder.eval(); next_head.eval()
        with torch.no_grad():
            val_total, val_rec, val_next = losses(val_x, val_mask, val_adj, False)
        history.append({
            "epoch": epoch + 1,
            "train_loss": round(float(total.detach()), 6),
            "train_masked_reconstruction_loss": round(float(rec.detach()), 6),
            "train_next_step_loss": round(float(nxt.detach()), 6),
            "validation_loss": round(float(val_total), 6),
            "validation_masked_reconstruction_loss": round(float(val_rec), 6),
            "validation_next_step_loss": round(float(val_next), 6),
        })
    return {
        "model": "NeuralTelemetryEncoder + linear reconstruction/next-step heads",
        "feature_names": list(FEATURE_NAMES),
        "train_episodes": split,
        "validation_episodes": len(samples) - split,
        "epochs": epochs,
        "history": history,
        "evidence_class": EVIDENCE_CLASS,
        "authority": "advisory_research_only",
        "limitations": [
            "synthetic simulator telemetry only",
            "validation split is by episode, not production environment",
            "linear prediction heads are research baselines, not calibrated forecasts",
            "no neural output is connected to planning, policy, actuation, or verification",
        ],
    }
