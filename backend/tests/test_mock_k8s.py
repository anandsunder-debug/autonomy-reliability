# AROS mock Kubernetes + Prometheus cluster tests: mock REST API, RBAC, k8s adapter episodes, determinism
import os
import re
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


READ, WRITE = _env("MOCK_K8S_READ_TOKEN"), _env("MOCK_K8S_WRITE_TOKEN")
S = requests.Session()
K8S = {"telemetry": "k8s-prometheus-adapter", "actuators": ["k8s-api-actuator", "sim-service-mesh", "sim-db-governor"]}


def run(**kw):
    return S.post(f"{BASE_URL}/api/episodes/run", json={"save": False, **K8S, **kw}, timeout=180)


def H(tok):
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def mock(cid, path, tok=READ, method="GET", **kw):
    return S.request(method, f"{BASE_URL}/api/mock/{cid}/{path}", headers=H(tok), timeout=30, **kw)


@pytest.fixture(scope="module")
def sat():
    r = run(fault_family="worker_saturation", size=60)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def fresh_cid():
    r = run(fault_family="healthy_control", size=25)
    assert r.status_code == 200, r.text
    return r.json()["cluster"]["id"]


# --- Mock cluster listing + K8s REST shapes
class TestMockApi:
    def test_list_clusters(self, sat):
        lst = S.get(f"{BASE_URL}/api/mock-clusters").json()
        assert any(c["id"] == sat["cluster"]["id"] for c in lst)
        assert len(lst) <= 8

    @pytest.mark.parametrize("path,kind", [
        ("k8s/apis/apps/v1/namespaces/workers/deployments", "DeploymentList"),
        ("k8s/api/v1/namespaces/workers/pods", "PodList"),
        ("k8s/api/v1/namespaces/data/services", "ServiceList"),
        ("k8s/api/v1/nodes", "NodeList")])
    def test_k8s_lists(self, sat, path, kind):
        cid = sat["cluster"]["id"]
        assert mock(cid, path, tok=None).status_code == 401
        assert mock(cid, path, tok="bogus").status_code == 401
        r = mock(cid, path)
        assert r.status_code == 200
        d = r.json()
        assert d["kind"] == kind and isinstance(d["items"], list) and len(d["items"]) > 0

    def test_prometheus(self, sat):
        cid = sat["cluster"]["id"]
        r = mock(cid, "prom/api/v1/query", params={"query": "max by (deployment) (aros_request_latency_ms)"})
        d = r.json()
        assert r.status_code == 200 and d["status"] == "success" and d["data"]["resultType"] == "vector"
        assert len(d["data"]["result"]) == 60
        r = mock(cid, "prom/api/v1/query", params={"query": 'aros_pressure_ratio{namespace="data"}'})
        res = r.json()["data"]["result"]
        assert res and all(s["metric"]["namespace"] == "data" and "pod" in s["metric"] for s in res)
        r = mock(cid, "prom/api/v1/query", params={"query": "rate(foo[5m])"})
        assert r.status_code == 400 and r.json()["errorType"] == "bad_data"

    def test_unknown_cluster(self):
        assert mock("nope000", "k8s/api/v1/nodes").status_code == 404
        assert S.get(f"{BASE_URL}/api/mock-clusters/nope000").status_code == 404


# --- RBAC + write subresources
class TestRbac:
    def test_scale_rbac(self, fresh_cid):
        cid = fresh_cid
        name = mock(cid, "k8s/apis/apps/v1/namespaces/workers/deployments").json()["items"][0]["metadata"]["name"]
        p = f"k8s/apis/apps/v1/namespaces/workers/deployments/{name}/scale"
        cur = mock(cid, p).json()["spec"]["replicas"]
        assert mock(cid, p, tok=READ, method="PATCH", json={"spec": {"replicas": cur + 1}}).status_code == 403
        r = mock(cid, p, tok=WRITE, method="PATCH", json={"spec": {"replicas": cur + 2}})
        assert r.status_code == 200 and r.json()["spec"]["replicas"] == cur + 2
        assert mock(cid, p).json()["spec"]["replicas"] == cur + 2
        r = mock(cid, p, tok=WRITE, method="PATCH", json={"spec": {"replicas": cur}})
        assert r.status_code == 200 and r.json()["spec"]["replicas"] == cur
        assert mock(cid, p, tok=WRITE, method="PATCH", json={"spec": {"replicas": 0}}).status_code == 422
        # restart
        dp = f"k8s/apis/apps/v1/namespaces/workers/deployments/{name}"
        body = {"spec": {"template": {"metadata": {"annotations": {"kubectl.kubernetes.io/restartedAt": "TEST_now"}}}}}
        r = mock(cid, dp, tok=WRITE, method="PATCH", json=body)
        assert r.status_code == 200
        assert r.json()["spec"]["template"]["metadata"]["annotations"]["kubectl.kubernetes.io/restartedAt"] == "TEST_now"
        assert mock(cid, dp, tok=WRITE, method="PATCH", json={"spec": {"paused": True}}).status_code == 422
        assert mock(cid, "k8s/apis/apps/v1/namespaces/workers/deployments/ghost/scale", tok=WRITE,
                    method="PATCH", json={"spec": {"replicas": 2}}).status_code == 404

    def test_rbac_check(self, fresh_cid):
        r = S.post(f"{BASE_URL}/api/mock-clusters/{fresh_cid}/rbac-check")
        assert r.status_code == 200
        assert [c["status"] for c in r.json()["checks"]] == [401, 403, 200]

    def test_console(self, fresh_cid):
        r = S.get(f"{BASE_URL}/api/mock-clusters/{fresh_cid}/console",
                  params={"path": "/prom/api/v1/query?query=max+by+(deployment)+(aros_queue_depth)"})
        assert r.status_code == 200 and r.json()["status"] == 200


# --- Episodes via the real HTTP adapter path
class TestK8sEpisode:
    def test_worker_saturation(self, sat):
        ev, cl = sat["evaluation"], sat["cluster"]
        rec = [r for f in sat["frames"] for r in f["receipts"]]
        k8s = [r for r in rec if r["actuator"] == "k8s-api-actuator"]
        assert k8s, rec
        scale = [r for r in k8s if r["action"] == "scale_worker"]
        assert scale and all(r["http_status"] == 200 for r in scale)
        assert re.match(r"PATCH k8s/apis/apps/v1/namespaces/workers/deployments/.+/scale$", scale[0]["api_call"])
        assert ev["missing_action_receipts"] == [] and ev["misdirected_actions"] == 0
        for k in ("deployments", "pods", "services", "cluster_nodes", "dependency_edges"):
            assert cl["discovery"][k] > 0, k
        assert cl["discovery"]["deployments"] == 60
        assert cl["clients"]["k8s-prometheus-adapter"]["calls"] > 0
        summ = S.get(f"{BASE_URL}/api/mock-clusters/{cl['id']}").json()
        dep = next(d for d in summ["deployments"] if d["name"] == scale[0]["target"])
        print("scaled", dep["name"], dep["replicas"], "n_scale", len(scale), ev["verdict"], ev["outcome"])
        assert dep["replicas"] == 2 + len([r for r in scale if r["target"] == dep["name"]])

    def test_memory_leak_restart(self):
        r = run(fault_family="memory_leak", size=60)
        assert r.status_code == 200, r.text
        d = r.json()
        rec = [x for f in d["frames"] for x in f["receipts"] if x["action"] == "restart_worker"]
        assert rec and rec[0]["actuator"] == "k8s-api-actuator" and rec[0]["http_status"] == 200
        summ = S.get(f"{BASE_URL}/api/mock-clusters/{d['cluster']['id']}").json()
        dep = next(x for x in summ["deployments"] if x["name"] == rec[0]["target"])
        assert dep["restarted_at"]
        assert d["evaluation"]["missing_action_receipts"] == [] and d["evaluation"]["misdirected_actions"] == 0
        print("leak:", d["evaluation"]["verdict"], d["evaluation"]["outcome"])

    def test_determinism_and_replay(self):
        a = run(fault_family="worker_saturation", size=60).json()
        b = run(fault_family="worker_saturation", size=60).json()
        assert a["ledger"]["head"] == b["ledger"]["head"]
        assert a["cluster"]["id"] != b["cluster"]["id"]
        s = S.post(f"{BASE_URL}/api/episodes/run", json={**K8S, "fault_family": "worker_saturation", "size": 60,
                                                          "save": True}, timeout=180).json()
        rp = S.post(f"{BASE_URL}/api/runs/{s['run_id']}/replay", timeout=180).json()
        assert rp["replay"]["identical"] is True
        assert s["ledger"]["head"] == a["ledger"]["head"]

    def test_size_cap(self):
        r = run(size=1001)
        assert r.status_code == 400 and "1000" in r.json()["detail"]

    @pytest.mark.parametrize("size", [1000])
    def test_size_1000(self, size):
        r = run(size=size, fault_family="worker_saturation")
        assert r.status_code == 200, r.text
        print("1000 perf:", r.json()["performance"]["total_ms"], r.json()["evaluation"]["verdict"])
