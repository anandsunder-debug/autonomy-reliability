# AROS live cluster timeline tests: per-tick snapshots on GET /api/mock-clusters/{cid}
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
S = requests.Session()
K8S = {"telemetry": "k8s-prometheus-adapter", "actuators": ["k8s-api-actuator", "sim-service-mesh", "sim-db-governor"]}


def episode(**kw):
    r = S.post(f"{BASE_URL}/api/episodes/run", json={"save": False, **K8S, **kw}, timeout=180)
    assert r.status_code == 200, r.text
    ep = r.json()
    s = S.get(f"{BASE_URL}/api/mock-clusters/{ep['cluster']['id']}", timeout=60)
    assert s.status_code == 200, s.text
    return ep, s.json()


@pytest.fixture(scope="module")
def sat():
    return episode(fault_family="worker_saturation", size=60, planner="aros-structural")


@pytest.fixture(scope="module")
def db_noact():
    return episode(fault_family="database_slowdown", size=60, planner="no-action")


@pytest.fixture(scope="module")
def leak():
    return episode(fault_family="memory_leak", size=60, planner="aros-structural")


# Timeline shape
def test_timeline_shape(sat):
    ep, s = sat
    tl = s["timeline"]
    assert isinstance(tl, list) and len(tl) == len(ep["frames"])
    n = len(s["deployments"])
    for k, snap in enumerate(tl):
        assert snap["tick"] == k + 1
        assert len(snap["replicas"]) == n and len(snap["ready"]) == n
        assert all(0 <= r <= p for r, p in zip(snap["ready"], snap["replicas"]))
        assert all(isinstance(i, int) and 0 <= i < n for i in snap["restarted"])


# Last snapshot matches live deployments
def test_last_snapshot_matches_live(sat):
    _, s = sat
    last = s["timeline"][-1]
    assert last["replicas"] == [d["replicas"] for d in s["deployments"]]
    assert last["ready"] == [d["ready"] for d in s["deployments"]]


# Scale-up appears at scale tick
def test_worker_scale_in_timeline(sat):
    ep, s = sat
    scale = [r for f in ep["frames"] for r in f["receipts"] if r.get("action") == "scale_worker" and r.get("status") == "executed"]
    assert scale, "no executed scale receipt"
    t = scale[0]["tick"]
    i = [d["name"] for d in s["deployments"]].index(scale[0]["target"])
    tl = s["timeline"]
    assert tl[t - 1]["replicas"][i] == 3
    if t >= 2:
        assert tl[t - 2]["replicas"][i] == 2
    assert all(snap["replicas"][i] == 2 for snap in tl[: t - 1])


# Degraded deployments have unready pods
def test_db_noaction_unready(db_noact):
    _, s = db_noact
    tl = s["timeline"]
    late = tl[len(tl) // 2:]
    assert any(any(r < p for r, p in zip(x["ready"], x["replicas"])) for x in late)
    assert all(x["ready"] == x["replicas"] for x in tl[:2]), "unready before injection"


# Rollout restart appears in restarted indices
def test_memory_leak_restart(leak):
    ep, s = leak
    rest = [r for f in ep["frames"] for r in f["receipts"] if r.get("action") == "restart_worker" and r.get("status") == "executed"]
    assert rest
    t = rest[0]["tick"]
    i = [d["name"] for d in s["deployments"]].index(rest[0]["target"])
    assert i in s["timeline"][t - 1]["restarted"]
    assert i not in s["timeline"][t - 2]["restarted"]


# Healthy control: all ready, constant replicas
def test_healthy_control_all_ready():
    _, s = episode(fault_family="healthy_control", size=25, planner="aros-structural")
    assert all(x["ready"] == x["replicas"] for x in s["timeline"])


# Size 1000 timeline payload
def test_size_1000_timeline():
    ep, s = episode(fault_family="worker_saturation", size=1000, planner="aros-structural")
    assert len(s["timeline"]) == len(ep["frames"])
    assert len(s["timeline"][0]["replicas"]) == 1000


# Non-k8s episode has no cluster
def test_sim_episode_no_cluster():
    r = S.post(f"{BASE_URL}/api/episodes/run", json={"save": False, "size": 25, "fault_family": "worker_saturation"}, timeout=120)
    assert r.status_code == 200
    assert r.json().get("cluster") is None


def test_unknown_cluster_404():
    assert S.get(f"{BASE_URL}/api/mock-clusters/doesnotexist", timeout=30).status_code == 404
