from fastapi.testclient import TestClient

from backend.server import app

client = TestClient(app)


def test_health_endpoint_returns_exact_zero_float_and_33_files():
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "EXACT_ZERO_FLOAT"
    assert data["file_count"] == 33
    assert data["root_sha512"].startswith("800f7713bfe860e4")


def test_legacy_execute_endpoint_runs_real_concordia_slot():
    resp = client.get("/api/execute")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "EXACT_ZERO_FLOAT"
    assert "Engine mock executed" not in resp.text
    assert data["m61_hash"] == 817799572208484660
    assert data["belnap_state"] == 3
    assert data["tau_verdict"] == 2
    assert (data["e_lead"] ^ data["e_trail"]) == 1


def test_batch_endpoint_runs_multithreaded_nogil_batch():
    resp = client.post("/api/v1/concordia/batch", json={"count": 64, "num_threads": 4})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok_count"] == 64
    assert data["unique_slots"] == 64
    assert data["status"] == "EXACT_ZERO_FLOAT"


def test_provenance_and_graph_endpoints_return_real_data():
    prov = client.get("/api/v1/provenance")
    assert prov.status_code == 200
    prov_data = prov.json()
    assert "rea_provenance" in prov_data
    assert "control_plane" in prov_data

    graph = client.get("/api/v1/graph")
    assert graph.status_code == 200
    graph_data = graph.json()
    assert "constructs" in graph_data
    assert "nest_census" in graph_data
    assert "branches" in graph_data
    assert "notebook_triage" in graph_data


def test_wasm_endpoint_serves_compiled_wasm_module():
    resp = client.get("/wasm/concordia_rs.wasm")
    assert resp.status_code == 200
    assert "application/wasm" in resp.headers.get("content-type", "")
    assert resp.content.startswith(b"\x00asm")


def test_root_serves_valid_html_workbench():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    assert '<meta name="color-scheme" content="light dark">' in resp.text
    assert "Linux Kernel Mainline Repository" not in resp.text
