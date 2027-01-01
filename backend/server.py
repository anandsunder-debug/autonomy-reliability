import asyncio
import logging
import os
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, field_validator
from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import DuplicateKeyError
from starlette.middleware.cors import CORSMiddleware

from aros.bench import benchmark
from aros.engine import run_episode
from aros.plugins import ACTIONS, build_registry, manifest_from_custom
from aros.simulation import FAMILIES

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


@api.get("/")
async def root():
    return {"product": "AROS", "status": "ok"}


@api.get("/catalog")
async def catalog():
    reg = await _registry()
    return {"families": [{"id": k, **v} for k, v in FAMILIES.items()], "actions": list(ACTIONS),
            "plugins": [m.as_dict() for m in reg.manifests()], "defaults": EpisodeConfig().model_dump()}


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
