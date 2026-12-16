"""Unified FastAPI Workbench Server for AutoPoET & Concordia Zero-Float Kernel."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pydantic
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.concordia_bridge import (  # noqa: E402
    WASM_PATH,
    execute_batch_mt,
    execute_slot,
    get_construct_graph_summary,
    get_manifest_status,
    get_nest_census,
)

FRONTEND_DIR = REPO_ROOT / "frontend"
DOCS_DIR = REPO_ROOT / "docs"


class BatchRequest(pydantic.BaseModel):
    count: int = 64
    seed_base: int = 0xCAFE_BABE_1337_0001
    gate_mask: int = 0x02
    tier: int = 3
    num_threads: int = 4


def _read_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"status": "NOT_YET_GENERATED", "path": str(path)}
    return json.loads(path.read_text(encoding="utf-8"))


app = FastAPI(
    title="AutoPoET x Concordia Zero-Float Workbench",
    version="1.2.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def api_health() -> dict[str, Any]:
    manifest = get_manifest_status()
    nest_audit = _read_json_if_exists(DOCS_DIR / "NEST_AGENT_AUDIT_RECEIPT.json")
    return {
        **manifest,
        "nest_verdict": nest_audit.get("structured_output", {}).get("verdict"),
    }


@app.get("/api/execute")
def api_execute(
    seed: int = Query(default=0xCAFE_BABE_1337_0001, ge=0),
    gate_mask: int = Query(default=0x02, ge=0),
    ba: int = Query(default=2, ge=0, le=3),
    bb: int = Query(default=1, ge=0, le=3),
    tier: int = Query(default=3, ge=0, le=6),
) -> dict[str, Any]:
    try:
        slot = execute_slot(seed=seed, gate_mask=gate_mask, ba=ba, bb=bb, tier=tier)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "status": "EXACT_ZERO_FLOAT" if slot["tau_verdict"] >= 1 else "FAIL_CLOSED",
        **slot,
    }


@app.post("/api/v1/concordia/batch")
def api_concordia_batch(req: BatchRequest) -> dict[str, Any]:
    try:
        return execute_batch_mt(
            count=req.count,
            seed_base=req.seed_base,
            gate_mask=req.gate_mask,
            tier=req.tier,
            num_threads=req.num_threads,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/provenance")
def api_provenance() -> dict[str, Any]:
    return {
        "rea_provenance": _read_json_if_exists(DOCS_DIR / "rea_evidence" / "REA_PROVENANCE_SUMMARY.json"),
        "control_plane": _read_json_if_exists(DOCS_DIR / "CONCORDIA_CONTROL_PLANE_REPORT.json"),
        "nest_audit": _read_json_if_exists(DOCS_DIR / "NEST_AGENT_AUDIT_RECEIPT.json"),
    }


@app.get("/api/v1/graph")
def api_graph() -> dict[str, Any]:
    branches_doc = _read_json_if_exists(DOCS_DIR / "BRANCH_RECONCILIATION_MANIFEST.json")
    triage_doc = _read_json_if_exists(DOCS_DIR / "NOTEBOOK_TRIAGE_SAMPLE.json")
    return {
        "constructs": get_construct_graph_summary(),
        "nest_census": get_nest_census(),
        "branches": branches_doc,
        "notebook_triage": triage_doc,
    }


@app.get("/wasm/concordia_rs.wasm")
def serve_wasm() -> FileResponse:
    if not WASM_PATH.exists():
        raise HTTPException(status_code=404, detail="concordia_rs.wasm not built")
    return FileResponse(path=str(WASM_PATH), media_type="application/wasm")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(path=str(FRONTEND_DIR / "index.html"), media_type="text/html")


@app.get("/styles.css")
def serve_css() -> FileResponse:
    return FileResponse(path=str(FRONTEND_DIR / "styles.css"), media_type="text/css")


@app.get("/app.js")
def serve_js() -> FileResponse:
    return FileResponse(path=str(FRONTEND_DIR / "app.js"), media_type="application/javascript")


if (FRONTEND_DIR).exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
