import asyncio
import time
import logging
import os
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal
import importlib.util

from dotenv import load_dotenv
import json
from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, field_validator
from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import DuplicateKeyError
from starlette.middleware.cors import CORSMiddleware

from aros.bench import benchmark
from aros.engine import run_episode
from aros.plugins import ACTIONS, build_registry, manifest_from_custom
from aros.simulation import FAMILIES
from aros.k8s_adapter import AdapterError
from aros.mockcluster import CLUSTERS, handle as mock_handle
from aros.neural_research import episode_to_sample, train_experiment

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

client = AsyncIOMotorClient(os.environ['MONGO_URL'])
db = client[os.environ['DB_NAME']]

INDEXES: dict[str, list[IndexModel]] = {
    "runs": [IndexModel([("id", ASCENDING)], name="id", unique=True),
             IndexModel([("created_at", DESCENDING)], name="created_desc")],
    "plugins": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                IndexModel([("name", ASCENDING)], name="name", unique=True)],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logging.getLogger(__name__).error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)


app = FastAPI()
api = APIRouter(prefix="/api")


class EpisodeConfig(BaseModel):
    size: int = Field(60, ge=10, le=2000)
    seed: int = Field(4242, ge=0, le=10**9)
    fault_family: str = "database_slowdown"
    severity: float = Field(1.0, ge=.3, le=1.5)
    ticks: int = Field(30, ge=10, le=60)
    planner: str = "aros-structural"
    telemetry: str = "synthetic-prometheus"
    actuators: List[str] = ["sim-k8s-operator", "sim-service-mesh", "sim-db-governor"]
    mode: Literal["observe_only", "simulation"] = "simulation"
    allowed_actions: List[str] = list(ACTIONS)
    action_budget: int = Field(4, ge=1, le=10)
    per_tick: int = Field(1, ge=1, le=3)
    min_pressure: float = Field(.75, ge=.5, le=1.2)
    min_margin: float = Field(.02, ge=0, le=1)
    save: bool = True

    @field_validator("fault_family")
    @classmethod
    def _family(cls, v):
        if v not in FAMILIES:
            raise ValueError(f"unknown fault family: {v}")
        return v

    @field_validator("allowed_actions")
    @classmethod
    def _actions(cls, v):
        bad = set(v) - set(ACTIONS)
        if bad:
            raise ValueError(f"unknown actions: {sorted(bad)}")
        return v


class NeuralExperimentRequest(BaseModel):
    episodes: int = Field(8, ge=4, le=16)
    size: int = Field(24, ge=10, le=80)
    ticks: int = Field(20, ge=12, le=40)
    epochs: int = Field(5, ge=1, le=30)
    seed: int = Field(20270101, ge=0, le=10**9)


class CustomPlugin(BaseModel):
    name: str = Field(min_length=3, max_length=48, pattern=r"^[a-z0-9][a-z0-9-]+$")
    version: str = Field("0.1.0", max_length=16)
    category: Literal["telemetry", "actuator"]
    description: str = Field("", max_length=200)
    noise: float = Field(.02, ge=0, le=.2)
    drop_rate: float = Field(0, ge=0, le=.6)
    lag: int = Field(0, ge=0, le=3)
    supported_actions: List[str] = []
    failure_rate: float = Field(0, ge=0, le=1)


class BenchRequest(BaseModel):
    sizes: List[int] = [25, 100, 250, 500, 1000, 2000]

    @field_validator("sizes")
    @classmethod
    def _sizes(cls, v):
        if not v or len(v) > 8 or any(not 10 <= s <= 2000 for s in v):
            raise ValueError("1-8 sizes between 10 and 2000")
        return sorted(set(v))


async def _registry(snapshot=()):
    docs = await db.plugins.find({}, {"_id": 0}).to_list(200)
    names = {d["name"] for d in docs}
    return build_registry(docs + [d for d in snapshot if d["name"] not in names])


async def _snapshot(cfg):
    used = [cfg["telemetry"], cfg["planner"], *cfg["actuators"]]
    return await db.plugins.find({"name": {"$in": used}}, {"_id": 0}).to_list(50)


def _run(cfg: dict, reg):
    try:
        return run_episode(cfg, reg)
    except KeyError as exc:
        raise HTTPException(400, str(exc).strip("'\""))
    except (ValueError, AdapterError) as exc:
        raise HTTPException(400, str(exc))


@api.get("/")
async def root():
    return {"product": "AROS", "status": "ok"}


@api.get("/catalog")
async def catalog():
    reg = await _registry()
    return {"families": [{"id": k, **v} for k, v in FAMILIES.items()], "actions": list(ACTIONS),
            "plugins": [m.as_dict() for m in reg.manifests()], "defaults": EpisodeConfig().model_dump()}


@api.get("/neural/status")
async def neural_status():
    torch_available = importlib.util.find_spec("torch") is not None
    core_available = importlib.util.find_spec("aros_mvp") is not None
    return {
        "available": torch_available and core_available,
        "torch_available": torch_available,
        "aros_neural_core_available": core_available,
        "install": "pip install -r backend/requirements-neural.txt",
        "evidence_class": "synthetic_simulator_only",
        "control_authority": "deterministic_planner_policy_gate_and_independent_verifier",
    }


@api.post("/neural/experiment")
async def neural_experiment(body: NeuralExperimentRequest):
    if importlib.util.find_spec("torch") is None or importlib.util.find_spec("aros_mvp") is None:
        raise HTTPException(503, "Neural dependencies are not installed; install backend/requirements-neural.txt")
    reg = await _registry()
    families = list(FAMILIES)
    samples = []
    for i in range(body.episodes):
        cfg = EpisodeConfig().model_dump(exclude={"save"})
        cfg.update(
            size=body.size,
            seed=body.seed + i,
            ticks=body.ticks,
            fault_family=families[i % len(families)],
            planner="no-action",
            telemetry="synthetic-prometheus",
            actuators=[],
            mode="observe_only",
            include_neural_telemetry=True,
        )
        result = await asyncio.to_thread(_run, cfg, reg)
        samples.append(episode_to_sample(result))
    try:
        trained = await asyncio.to_thread(train_experiment, samples, body.epochs, body.seed)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    return {
        "dataset": {
            "episodes": body.episodes,
            "nodes_per_episode": body.size,
            "ticks_per_episode": body.ticks,
            "fault_families": families,
            "split_unit": "episode",
        },
        "training": trained,
        "evidence_class": "synthetic_simulator_only",
        "neural_actuation_enabled": False,
        "deterministic_control_path_unchanged": True,
    }


@api.get("/plugins")
async def plugins():
    reg = await _registry()
    customs = await db.plugins.find({}, {"_id": 0}).to_list(200)
    return {"plugins": [m.as_dict() for m in reg.manifests()], "load_report": reg.load_report,
            "custom": customs, "entry_point_group": "aros.connectors", "api_version": "1.0"}


@api.post("/plugins")
async def add_plugin(body: CustomPlugin):
    doc = body.model_dump()
    try:
        manifest_from_custom(doc)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    reg = await _registry()
    if body.name in {m.name for m in reg.manifests()}:
        raise HTTPException(409, f"connector already registered: {body.name}")
    doc["id"] = str(uuid.uuid4())
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    try:
        await db.plugins.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, f"connector already registered: {body.name}")
    doc.pop("_id", None)
    return doc


@api.delete("/plugins/{plugin_id}")
async def delete_plugin(plugin_id: str):
    res = await db.plugins.delete_one({"id": plugin_id})
    if not res.deleted_count:
        raise HTTPException(404, "plugin not found")
    return {"deleted": plugin_id}


@api.post("/episodes/run")
async def run(body: EpisodeConfig):
    reg = await _registry()
    cfg = body.model_dump(exclude={"save"})
    result = await asyncio.to_thread(_run, cfg, reg)
    if body.save:
        ev = result["evaluation"]
        doc = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), "config": cfg,
               "verdict": ev["verdict"], "outcome": ev["outcome"], "ledger_head": result["ledger"]["head"],
               "ledger_length": result["ledger"]["length"], "nodes": cfg["size"],
               "metrics": {k: ev[k] for k in ("fault_onset_tick", "recovery_confirmed_at_tick", "prediction_lead_ticks",
                                              "executed_actions", "misdirected_actions", "false_interventions",
                                              "degraded_node_ticks", "peak_degraded_nodes")},
               "performance": result["performance"], "plugin_snapshot": await _snapshot(cfg)}
        await db.runs.insert_one(doc)
        result["run_id"] = doc["id"]
    return result


@api.get("/runs")
async def runs():
    return await db.runs.find({}, {"_id": 0, "plugin_snapshot": 0}).sort("created_at", -1).to_list(100)


@api.get("/runs/{run_id}")
async def get_run(run_id: str):
    doc = await db.runs.find_one({"id": run_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "run not found")
    return doc


@api.post("/runs/{run_id}/replay")
async def replay(run_id: str):
    doc = await db.runs.find_one({"id": run_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "run not found")
    reg = await _registry(doc.get("plugin_snapshot", []))
    result = await asyncio.to_thread(_run, doc["config"], reg)
    head = result["ledger"]["head"]
    result["run_id"] = run_id
    result["replay"] = {"original_head": doc["ledger_head"], "replayed_head": head,
                        "identical": head == doc["ledger_head"],
                        "original_length": doc["ledger_length"], "replayed_length": result["ledger"]["length"]}
    return result


@api.post("/scale/benchmark")
async def scale(body: BenchRequest):
    reg = await _registry()
    return await asyncio.to_thread(benchmark, body.sizes, reg)


def _tokens():
    return os.environ["MOCK_K8S_READ_TOKEN"], os.environ["MOCK_K8S_WRITE_TOKEN"]


def _cluster(cid):
    c = CLUSTERS.get(cid)
    if c is None:
        raise HTTPException(404, "mock cluster not found (clusters live in memory; run a new episode)")
    return c


@api.api_route("/mock/{cid}/{rest:path}", methods=["GET", "PATCH"])
async def mock_api(cid: str, rest: str, request: Request):
    c = _cluster(cid)
    a = time.perf_counter()
    body = None
    if request.method == "PATCH":
        try:
            body = json.loads(await request.body() or b"{}")
        except ValueError:
            body = None
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else None
    status, payload = mock_handle(c, request.method, rest, dict(request.query_params), body, token, *_tokens(),
                                  key=request.headers.get("x-aros-idempotency-key"))
    raw = json.dumps(payload, separators=(",", ":")).encode()
    c.record(request.method, "/" + rest + (f"?{request.url.query}" if request.url.query else ""), status,
             (time.perf_counter() - a) * 1000, len(raw))
    return Response(raw, status_code=status, media_type="application/json")


@api.get("/mock-clusters")
async def mock_clusters():
    return CLUSTERS.list()


@api.get("/mock-clusters/{cid}")
async def mock_cluster(cid: str):
    return _cluster(cid).summary()




@api.get("/mock-clusters/{cid}/console")
async def mock_console(cid: str, path: str):
    c = _cluster(cid)
    rest, _, qs = path.lstrip("/").partition("?")
    params = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
    from urllib.parse import unquote_plus
    params = {k: unquote_plus(v) for k, v in params.items()}
    status, payload = mock_handle(c, "GET", rest, params, None, _tokens()[0], *_tokens())
    c.record("GET", "/" + path.lstrip("/") + " [console]", status, 0, len(json.dumps(payload)))
    return {"status": status, "body": payload}


@api.post("/mock-clusters/{cid}/rbac-check")
async def rbac_check(cid: str):
    c = _cluster(cid)
    read, write = _tokens()
    i = next((i for i, k in enumerate(c.topo.kinds) if k == "worker"), None)
    if i is None:
        raise HTTPException(422, "cluster has no worker deployment")
    path = f"k8s/apis/apps/v1/namespaces/workers/deployments/{c.topo.ids[i]}/scale"
    body = {"spec": {"replicas": c.sim.replicas[i]}}
    checks = []
    for label, tok in (("no token", None), ("read-only telemetry token", read)):
        status, payload = mock_handle(c, "PATCH", path, {}, body, tok, read, write)
        c.record("PATCH", f"/{path} [rbac-check: {label}]", status, 0, len(json.dumps(payload)))
        checks.append({"token": label, "request": f"PATCH /{path}", "status": status, "message": payload.get("message")})
    status, payload = mock_handle(c, "GET", path, {}, None, read, read, write)
    checks.append({"token": "read-only telemetry token", "request": f"GET /{path}", "status": status, "message": "read allowed"})
    return {"checks": checks}


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=True,
                   allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
                   allow_methods=["*"], allow_headers=["*"])
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(ensure_indexes())


@app.on_event("shutdown")
async def shutdown_db_client():
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()
