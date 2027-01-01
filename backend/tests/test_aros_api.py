# AROS playground API regression tests: episodes, determinism, policy gate, plugins, scale, runs
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
S = requests.Session()
DB_FAULT = "database_slowdown"


def run(**kw):
    body = {"save": False, **kw}
    return S.post(f"{BASE_URL}/api/episodes/run", json=body, timeout=120)


def all_decisions(res):
    return [f["decision"] for f in res["frames"]]


# --- Episode basics
class TestEpisode:
    def test_default_run_shape(self):
        r = run()
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["frames"]) == 30
        assert d["evaluation"]["verdict"] in ("PASS", "FAIL")
        assert d["ledger"]["integrity"] is True
        assert d["ledger"]["length"] == len(d["ledger"]["events"])
        assert "cycle_mean_ms" in d["performance"]
        assert "run_id" not in d
        assert "neural_telemetry" not in d["frames"][0]
        print("default:", d["evaluation"]["verdict"], d["evaluation"]["outcome"], d["performance"]["total_ms"])

    @pytest.mark.parametrize("fam", ["worker_saturation", "database_slowdown", "network_partition",
                                     "cache_stampede", "memory_leak", "multi_fault"])
    def test_families_structural(self, fam):
        r = run(fault_family=fam, size=120, seed=7)
        assert r.status_code == 200, r.text
        ev = r.json()["evaluation"]
        print(fam, ev["verdict"], ev["outcome"], ev["executed_actions"], ev["misdirected_actions"])
        assert ev["ledger_integrity"] is True

    def test_large_2000(self):
        r = run(size=2000, ticks=60, fault_family="multi_fault")
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["topology"]["nodes"]) == 2000
        print("2000 perf", d["performance"])

    def test_healthy_control_clean(self):
        ev = run(fault_family="healthy_control").json()["evaluation"]
        assert ev["verdict"] == "PASS" and ev["outcome"] == "CLEAN_NO_ACTION", ev

    def test_no_action_planner_fails(self):
        for fam in ["database_slowdown", "worker_saturation", "multi_fault"]:
            ev = run(fault_family=fam, planner="no-action").json()["evaluation"]
            assert ev["verdict"] == "FAIL" and ev["outcome"] == "UNRESOLVED", (fam, ev["outcome"])
            assert ev["executed_actions"] == 0

    @pytest.mark.parametrize("planner", ["fixed-threshold", "random-intervention"])
    def test_baseline_planners(self, planner):
        r = run(planner=planner)
        assert r.status_code == 200
        print(planner, r.json()["evaluation"]["outcome"])


# --- Determinism & replay
class TestDeterminism:
    def test_same_config_same_head(self):
        cfg = dict(size=300, seed=99, fault_family="multi_fault", telemetry="lossy-edge-agent",
                   actuators=["flaky-legacy-runbook"])
        a, b = run(**cfg).json(), run(**cfg).json()
        assert a["ledger"]["head"] == b["ledger"]["head"]
        c = run(**{**cfg, "seed": 100}).json()
        assert c["ledger"]["head"] != a["ledger"]["head"]

    def test_save_get_replay(self):
        r = run(save=True, size=80, seed=11)
        d = r.json()
        rid = d["run_id"]
        g = S.get(f"{BASE_URL}/api/runs/{rid}").json()
        assert g["ledger_head"] == d["ledger"]["head"] and "_id" not in g
        assert any(x["id"] == rid for x in S.get(f"{BASE_URL}/api/runs").json())
        rp = S.post(f"{BASE_URL}/api/runs/{rid}/replay").json()
        assert rp["replay"]["identical"] is True

    def test_missing_run_404(self):
        assert S.get(f"{BASE_URL}/api/runs/nope").status_code == 404
        assert S.post(f"{BASE_URL}/api/runs/nope/replay").status_code == 404


# --- Policy gate
class TestGate:
    def test_observe_only(self):
        d = run(mode="observe_only").json()
        assert d["evaluation"]["executed_actions"] == 0
        assert all(not f["receipts"] for f in d["frames"])
        reasons = {x["reason"] for x in all_decisions(d) if x["proposed"]}
        assert reasons == {"observe_only_mode"}, reasons
        assert all(x["status"] == "ABSTAIN" for x in all_decisions(d))

    def test_not_allowlisted(self):
        allowed = ["scale_worker", "restart_worker", "shed_ingress_load", "shift_cache_traffic", "reroute_path"]
        d = run(fault_family=DB_FAULT, allowed_actions=allowed).json()
        blocked = [x for x in all_decisions(d) if x["status"] == "GATE_BLOCKED"]
        assert blocked and any(x["reason"] == "action_not_allowlisted" for x in blocked)

    def test_no_actuator(self):
        d = run(fault_family=DB_FAULT, actuators=["sim-k8s-operator", "sim-service-mesh"]).json()
        reasons = {b["reason"] for x in all_decisions(d) for b in x["blocked"]}
        assert "no_enabled_actuator_supports_action" in reasons, reasons

    def test_empty_actuators(self):
        r = run(actuators=[])
        print("empty actuators", r.status_code)
        assert r.status_code in (200, 422)


# --- Validation
class TestValidation:
    @pytest.mark.parametrize("body", [{"size": 5}, {"fault_family": "bogus"}, {"allowed_actions": ["nuke"]},
                                      {"ticks": 100}, {"severity": 2}, {"mode": "prod"}])
    def test_422(self, body):
        assert run(**body).status_code == 422

    @pytest.mark.parametrize("body", [{"telemetry": "nope"}, {"planner": "nope"}, {"actuators": ["nope"]},
                                      {"telemetry": "sim-k8s-operator"}, {"telemetry": "community-chaos-actuator"}])
    def test_400(self, body):
        r = run(**body)
        assert r.status_code == 400, r.text


# --- Plugins
class TestPlugins:
    def test_load_report(self):
        d = S.get(f"{BASE_URL}/api/plugins").json()
        rep = {x["name"]: x["status"] for x in d["load_report"]}
        assert rep["broken-exporter"] == "rejected"
        assert rep["future-api-connector"] == "rejected"
        assert rep["community-chaos-actuator"] == "skipped"
        assert rep["vendor-apm-bridge"] == "loaded"
        names = {p["name"] for p in d["plugins"]}
        assert {"synthetic-prometheus", "aros-structural", "vendor-apm-bridge"} <= names
        assert "broken-exporter" not in names

    def test_validation(self):
        p = f"{BASE_URL}/api/plugins"
        assert S.post(p, json={"name": "test-act-x", "category": "actuator", "supported_actions": []}).status_code == 422
        assert S.post(p, json={"name": "Bad Name!", "category": "telemetry"}).status_code == 422
        assert S.post(p, json={"name": "synthetic-prometheus", "category": "telemetry"}).status_code == 409
        assert S.post(p, json={"name": "test-a", "category": "actuator", "supported_actions": ["nuke"]}).status_code == 422

    def test_custom_lifecycle(self):
        p = f"{BASE_URL}/api/plugins"
        tel = S.post(p, json={"name": "test-tel-pytest", "category": "telemetry", "noise": .05, "drop_rate": .1, "lag": 1})
        act = S.post(p, json={"name": "test-act-pytest", "category": "actuator",
                              "supported_actions": ["shed_database_load"], "failure_rate": 0})
        ids = [x.json().get("id") for x in (tel, act) if x.status_code == 200]
        try:
            assert tel.status_code == 200 and act.status_code == 200, (tel.text, act.text)
            assert S.post(p, json={"name": "test-tel-pytest", "category": "telemetry"}).status_code == 409
            cat = {x["name"]: x for x in S.get(f"{BASE_URL}/api/catalog").json()["plugins"]}
            assert cat["test-tel-pytest"]["source"] == "custom"
            r = run(telemetry="test-tel-pytest", actuators=["test-act-pytest"], fault_family=DB_FAULT)
            assert r.status_code == 200, r.text
            ev = r.json()["evaluation"]
            print("custom run", ev["outcome"], ev["executed_actions"])
            assert r.json()["ledger"]["events"][0]["payload"]["telemetry"] == "test-tel-pytest"
        finally:
            for i in ids:
                assert S.delete(f"{p}/{i}").status_code == 200
        names = {x["name"] for x in S.get(f"{BASE_URL}/api/catalog").json()["plugins"]}
        assert "test-tel-pytest" not in names
        assert S.delete(f"{p}/{ids[0]}").status_code == 404


# --- Scale benchmark
class TestScale:
    def test_bench(self):
        r = S.post(f"{BASE_URL}/api/scale/benchmark", json={"sizes": [25, 100, 500]}, timeout=180)
        assert r.status_code == 200, r.text
        d = r.json()
        rows = d["rows"] if isinstance(d, dict) else d
        assert [x["nodes"] if "nodes" in x else x.get("size") for x in rows] == [25, 100, 500]
        for x in rows:
            for k in ("bitset_rank_ms", "legacy_rank_ms", "speedup", "cycle_mean_ms"):
                assert k in x
        print(rows)

    def test_bench_invalid(self):
        assert S.post(f"{BASE_URL}/api/scale/benchmark", json={"sizes": [5]}).status_code == 422
        assert S.post(f"{BASE_URL}/api/scale/benchmark", json={"sizes": []}).status_code == 422


class TestNeuralResearch:
    def test_neural_status_is_explicit_about_optional_dependencies(self):
        r = S.get(f"{BASE_URL}/api/neural/status")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["evidence_class"] == "synthetic_simulator_only"
        assert d["control_authority"] == "deterministic_planner_policy_gate_and_independent_verifier"
        assert d["available"] == (d["torch_available"] and d["aros_neural_core_available"])
