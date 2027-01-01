"""Bounded lifecycle episode: topology → telemetry → assess → plan → gate → dispatch → verify → ledger."""
from array import array
import hashlib
import json
import time

from .topology import generate_topology
from .simulation import FleetSimulator, FAMILIES
from .planners import AgentView, Planner
from .plugins import ACTIONS
from .mockcluster import CLUSTERS

MOCK_CAP = 1000

PHASES = ("observe", "assess", "plan", "gate", "dispatch", "verify", "persist")


def _h(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


class Ledger:
    def __init__(self):
        self.events = []

    def append(self, etype, tick, payload):
        prev = self.events[-1]["sha256"] if self.events else "GENESIS"
        body = {"seq": len(self.events), "tick": tick, "type": etype, "payload": payload, "previous": prev}
        self.events.append({**body, "sha256": _h(body)})

    def verify(self):
        prev = "GENESIS"
        for i, e in enumerate(self.events):
            body = {k: e[k] for k in ("seq", "tick", "type", "payload", "previous")}
            if e["seq"] != i or e["previous"] != prev or _h(body) != e["sha256"]:
                return False
            prev = e["sha256"]
        return True

    @property
    def head(self):
        return self.events[-1]["sha256"] if self.events else "GENESIS"


class IndependentVerifier:
    """Evaluator side: reads simulator ground truth, never agent claims."""
    def __init__(self, sim):
        self.sim = sim
        self.degraded = []

    def record(self, tick):
        mask = self.sim.healthy_mask()
        bad = mask.count(False)
        self.degraded.append((tick, bad))
        return bad

    def evaluate(self, prediction, receipts, ledger_ok):
        sim, topo = self.sim, self.sim.topo
        onset = next((t for t, b in self.degraded if b > 0), None)
        streak, recovered = 0, None
        for t, b in self.degraded:
            if onset is None or t <= onset:
                continue
            streak = streak + 1 if b == 0 else 0
            if streak >= 3 and recovered is None:
                recovered = t
        applied_ids = {a["action_id"] for a in sim.applied}
        executed = [r for r in receipts if r["status"] == "executed"]
        missing = sorted(r["action_id"] for r in executed if r["action_id"] not in applied_ids)
        origins = {o["node"] for o in sim.origins}
        misdirected = [a for a in sim.applied if a["remedied_fault"] is None]
        healthy_control = sim.family == "healthy_control"
        pred_ok = bool(prediction and (onset is None or prediction["recorded_tick"] < onset))
        pred_target = bool(prediction and prediction["node"] in {topo.ids[o] for o in origins})
        all_mitigated = all(o["mitigated"] for o in sim.origins)
        if healthy_control:
            outcome = "CLEAN_NO_ACTION" if not executed else "FALSE_INTERVENTION"
        elif onset is None:
            outcome = "PREVENTED_BEFORE_IMPACT" if all_mitigated else "NO_IMPACT_OBSERVED"
        else:
            outcome = "RECOVERED" if recovered is not None else "UNRESOLVED"
        verdict = outcome in ("CLEAN_NO_ACTION", "PREVENTED_BEFORE_IMPACT", "RECOVERED") and not missing and ledger_ok
        return {
            "verdict": "PASS" if verdict else "FAIL",
            "outcome": outcome,
            "fault_family": sim.family,
            "fault_origins": [{"node": topo.ids[o["node"]], "kind": topo.kinds[o["node"]], "family": o["family"],
                               "remedy": o["remedy"], "mitigated": o["mitigated"], "mitigated_tick": o["mitigated_tick"]}
                              for o in sim.origins],
            "fault_onset_tick": onset,
            "fault_independently_observed": onset is not None,
            "prediction": prediction,
            "prediction_recorded_before_fault": pred_ok,
            "prediction_lead_ticks": ((onset if onset is not None else prediction["predicted_breach_tick"]) - prediction["recorded_tick"]) if pred_ok else None,
            "prediction_target_is_origin": pred_target,
            "claimed_actions": len(receipts),
            "executed_actions": len(executed),
            "failed_actions": len(receipts) - len(executed),
            "independently_confirmed_actions": len(executed) - len(missing),
            "missing_action_receipts": missing,
            "misdirected_actions": len(misdirected),
            "false_interventions": len(executed) if healthy_control else 0,
            "recovery_independently_confirmed": recovered is not None,
            "recovery_confirmed_at_tick": recovered,
            "time_to_recover_ticks": recovered - onset if recovered and onset is not None else None,
            "degraded_node_ticks": sum(b for _, b in self.degraded),
            "peak_degraded_nodes": max((b for _, b in self.degraded), default=0),
            "ledger_integrity": ledger_ok,
            "evidence_authority": "INDEPENDENT_SIMULATOR_EVALUATOR",
        }


def _gate(cfg, plan, used, registry_actuators):
    if not plan["proposals"]:
        return "ABSTAIN", "no_candidate_above_min_pressure", [], []
    if cfg["mode"] == "observe_only":
        return "ABSTAIN", "observe_only_mode", [], []
    if plan["margin"] < cfg["min_margin"]:
        return "ABSTAIN", "confidence_margin_below_policy", [], []
    selected, blocked = [], []
    for pr in plan["proposals"]:
        if pr["action"] not in cfg["allowed_actions"]:
            blocked.append({**pr, "reason": "action_not_allowlisted"})
            continue
        if used + len(selected) >= cfg["action_budget"]:
            blocked.append({**pr, "reason": "action_budget_exhausted"})
            continue
        act = next((a for a in registry_actuators if a.supports(pr["action"])), None)
        if act is None:
            blocked.append({**pr, "reason": "no_enabled_actuator_supports_action"})
            continue
        selected.append({**pr, "actuator": act})
    if selected:
        return "DISPATCHED", "policy_and_confidence_passed", selected, blocked
    return "GATE_BLOCKED", blocked[0]["reason"], [], blocked


def run_episode(cfg, registry):
    """cfg keys: size, seed, fault_family, severity, ticks, planner, telemetry, actuators,
    mode, allowed_actions, action_budget, per_tick, min_pressure, min_margin."""
    t0 = time.perf_counter()
    telemetry = registry.get(cfg["telemetry"], "telemetry")
    planner_plugin = registry.get(cfg["planner"], "planner")
    actuators = [registry.get(a, "actuator") for a in cfg["actuators"]]
    registry.get("independent-ground-truth-verifier", "verifier")
    topo = generate_topology(cfg["size"], cfg["seed"])
    ticks, seed = cfg["ticks"], cfg["seed"]
    inject = max(3, ticks // 5)
    sim = FleetSimulator(topo, cfg["fault_family"], cfg["severity"], seed, inject)
    cluster, agent_topo = None, topo
    needs = [o for o in [telemetry, *actuators] if getattr(o, "needs_cluster", False)]
    if needs:
        if topo.n > MOCK_CAP:
            raise ValueError(f"the mock Kubernetes cluster supports at most {MOCK_CAP} deployments")
        cluster = CLUSTERS.create(topo, sim)
        for o in needs:
            o.bind({"cluster_id": cluster.id})
    if getattr(telemetry, "needs_cluster", False):
        agent_topo = telemetry.discover()
        if agent_topo.ids != topo.ids or agent_topo.edges != topo.edges:
            raise ValueError("topology discovered from Kubernetes does not match the cluster")
    agent_topo.build_reach()
    accept_ms = (time.perf_counter() - t0) * 1000
    verifier = IndependentVerifier(sim)
    view = AgentView(topo.n)
    planner = Planner(planner_plugin.strategy, agent_topo, seed, inject)
    ledger = Ledger()
    ledger.append("topology_accepted", 0, {"nodes": agent_topo.n, "edges": len(agent_topo.edges), "digest": agent_topo.digest,
                                           "source": "kubernetes_api" if agent_topo is not topo else "generator",
                                           "telemetry": telemetry.manifest.name, "planner": planner_plugin.manifest.name,
                                           "actuators": [a.manifest.name for a in actuators]})
    frames, receipts, cooldown_until = [], [], {}
    used = 0
    for tick in range(1, ticks + 1):
        tm = {}
        sim.step(tick)
        if cluster:
            cluster.tick = tick
        a = time.perf_counter()
        obs = telemetry.collect(sim.history, tick, seed)
        view.ingest(obs)
        b = time.perf_counter(); tm["observe"] = b - a
        cooldown = {i for i, t in cooldown_until.items() if t > tick}
        prev_pred = planner.prediction
        plan = planner.plan(view, tick, cfg["min_pressure"], cfg["per_tick"], cooldown)
        c = time.perf_counter(); tm["assess"] = planner.assess_s; tm["plan"] = (c - b) - planner.assess_s
        status, reason, selected, blocked = _gate(cfg, plan, used, actuators)
        d = time.perf_counter(); tm["gate"] = d - c
        tick_receipts = []
        for k, s in enumerate(selected):
            key = f"aros:{tick}:{topo.ids[s['target']]}:{s['action']}:{k}"
            r = s["actuator"].execute(s["action"], key, seed, target=topo.ids[s["target"]], kind=topo.kinds[s["target"]], tick=tick)
            r.update(target=topo.ids[s["target"]], action=s["action"], tick=tick)
            if r["status"] == "executed" and not getattr(s["actuator"], "needs_cluster", False):
                sim.apply(s["target"], s["action"], tick, key)
            cooldown_until[s["target"]] = tick + 3
            used += 1
            tick_receipts.append(r)
        receipts.extend(tick_receipts)
        e = time.perf_counter(); tm["dispatch"] = e - d
        degraded = verifier.record(tick)
        if cluster:
            cluster.snapshot()
        f = time.perf_counter(); tm["verify"] = f - e
        dropped = sum(1 for o in obs if o is None)
        flat = array("d")
        for o in obs:
            flat.extend((-1.0, -1.0, -1.0) if o is None else o[:3])
        obs_digest = hashlib.sha256(flat.tobytes()).hexdigest()
        ledger.append("telemetry_observed", tick, {"digest": obs_digest, "observed": topo.n - dropped, "dropped": dropped})
        decision = {"status": status, "reason": reason, "margin": plan["margin"],
                    "top_hypothesis": plan["hypotheses"][0]["node"] if plan["hypotheses"] else None,
                    "proposed": [{"target": topo.ids[p["target"]], "action": p["action"]} for p in plan["proposals"]],
                    "blocked": [{"target": topo.ids[x["target"]], "action": x["action"], "reason": x["reason"]} for x in blocked]}
        ledger.append("decision_recorded", tick, decision)
        if tick_receipts:
            ledger.append("dispatch_recorded", tick, {"receipts": tick_receipts, "claimed_recovery": False})
        if planner.prediction and prev_pred is None:
            ledger.append("prediction_recorded", tick, planner.prediction)
        ledger.append("ground_truth_sample", tick, {"degraded_nodes": degraded})
        g = time.perf_counter(); tm["persist"] = g - f
        truth_p, truth_lat = sim.p, sim.lat
        frames.append({
            "tick": tick,
            **({"neural_telemetry": [None if o is None else list(o) for o in obs]} if cfg.get("include_neural_telemetry", False) else {}),
            "truth": [min(160, int(v * 100)) for v in truth_p],
            "observed": [-1 if o is None else min(160, int(o[0] * 100)) for o in obs],
            "healthy_pct": round(100 * (topo.n - degraded) / topo.n, 2),
            "degraded": degraded,
            "mean_latency": round(sum(truth_lat) / topo.n, 2),
            "max_pressure": round(max(truth_p), 3),
            "decision": decision,
            "hypotheses": plan["hypotheses"],
            "basis": plan["basis"],
            "receipts": tick_receipts,
            "prediction": planner.prediction if planner.prediction and prev_pred is None else None,
            "timings_ms": {k: round(v * 1000, 3) for k, v in tm.items()},
        })
    ledger_ok = ledger.verify()
    result = verifier.evaluate(planner.prediction, receipts, ledger_ok)
    ledger.append("verification_recorded", ticks, {k: v for k, v in result.items() if k != "fault_origins"})
    total_ms = (time.perf_counter() - t0) * 1000
    phase_tot = {p: round(sum(fr["timings_ms"][p] for fr in frames), 3) for p in PHASES}
    cycle_ms = [sum(fr["timings_ms"].values()) for fr in frames]
    srt = sorted(cycle_ms)
    perf = {"accept_topology_ms": round(accept_ms, 3), "total_ms": round(total_ms, 2),
            "phase_totals_ms": phase_tot,
            "cycle_mean_ms": round(sum(cycle_ms) / len(cycle_ms), 3),
            "cycle_p95_ms": round(srt[min(len(srt) - 1, int(.95 * len(srt)))], 3),
            "node_cycles_per_sec": round(topo.n * ticks / (sum(cycle_ms) / 1000), 0) if sum(cycle_ms) else None}
    return {
        "config": {k: v for k, v in cfg.items()},
        "topology": {"nodes": topo.nodes, "edges": topo.edges, "digest": topo.digest,
                     "counts": {k: topo.kinds.count(k) for k in ("network", "api", "worker", "cache", "database")}},
        "inject_tick": inject,
        "frames": frames,
        "evaluation": result,
        "ledger": {"events": ledger.events, "head": ledger.head, "integrity": ledger.verify(), "length": len(ledger.events)},
        "performance": perf,
        "family_info": FAMILIES[cfg["fault_family"]],
        "actions_catalog": list(ACTIONS),
        "production_actuation": False,
        "cluster": None if cluster is None else {
            "id": cluster.id, "discovery": getattr(telemetry, "discovery", None), "stats": dict(cluster.stats),
            "clients": {o.manifest.name: {"calls": o.http.calls, "bytes": o.http.bytes, "ms": round(o.http.ms, 2)} for o in needs}},
        "evidence_class": "synthetic_simulation",
    }
