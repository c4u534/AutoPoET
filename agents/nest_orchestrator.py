"""Air-gapped Concordia Nest Multi-Agent Orchestrator using Google Antigravity SDK."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pydantic
from google.antigravity import Agent, LocalAgentConfig, types
from google.antigravity.hooks import hooks, policy

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.concordia_bridge import (  # noqa: E402
    CONCORDIA_ROOT,
    execute_batch_mt,
    execute_slot,
    get_construct_graph_summary,
    get_manifest_status,
)

NEST_DIR = REPO_ROOT / "2026-11-16-launch" / "nest"
BERTHS_DIR = NEST_DIR / "berths"

_FORBIDDEN_HEADER_RE = re.compile(
    r'^\s*#\s*include\s*[<"]\s*(math\.h|fenv\.h|complex\.h|tgmath\.h|float\.h|immintrin\.h|xmmintrin\.h|arm_neon\.h)\s*[>"]',
    re.MULTILINE,
)
_FORBIDDEN_TYPE_RE = re.compile(
    r"\b(float|double|f32|f64|_Float16|_Float32|_Float64|_Float128|__float80|__float128)\b"
)

AUDIT_LOG: list[dict[str, str]] = []


class ConcordiaAuditDecision(pydantic.BaseModel):
    verdict: str
    fpu_opcode_hits: int
    checks_passed: int
    checks_total: int
    summary: str
    recommended_actions: list[str]


def _strip_c_comments(text: str) -> str:
    return re.sub(r"//[^\n]*|/\*.*?\*/", " ", text, flags=re.DOTALL)


def check_zero_float_containment(target_path: str, content: str) -> tuple[bool, str]:
    normalized = target_path.replace("\\", "/")
    in_native_core = (
        "/c_core/" in f"/{normalized}"
        or normalized.startswith("c_core/")
        or "/rust_core/" in f"/{normalized}"
        or normalized.startswith("rust_core/")
    )
    if not in_native_core:
        return True, "outside native core"

    if _FORBIDDEN_HEADER_RE.search(content):
        return False, f"Zero-float containment violation: forbidden math/SIMD header in {normalized}"

    cleaned = _strip_c_comments(content)
    match = _FORBIDDEN_TYPE_RE.search(cleaned)
    if match:
        return (
            False,
            f"Zero-float containment violation: forbidden floating-point type '{match.group(1)}' in {normalized}",
        )
    return True, "zero-float clean"


def evaluate_concordia_c_core(
    candidate_path: str = "",
) -> str:
    """Run the standalone AlphaEvolve 4-stage zero-float C11 gate across the Air Gap.

    Args:
        candidate_path: Path to the C11 kernel file (defaults to sealed concordia_core.c).
    """
    target = Path(candidate_path) if candidate_path else (CONCORDIA_ROOT / "c_core" / "concordia_core.c")
    if not target.is_absolute():
        target = REPO_ROOT / target
    evaluator = CONCORDIA_ROOT / "scripts" / "alphaevolve_zero_float_evaluator.py"
    proc = subprocess.run(
        [sys.executable, str(evaluator), str(target), "--arch", "x86_64", "--json"],
        cwd=str(CONCORDIA_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        return json.dumps({"passed": False, "error": proc.stderr.strip()})
    return proc.stdout.strip()


def run_concordia_rust_and_ffi_gates() -> str:
    """Verify the sealed Concordia manifest, execute Cython nogil slot/batch, and run Rust tests."""
    manifest = get_manifest_status()
    slot_res = execute_slot(0xCAFE_BABE_1337_0001, 0x02, 2, 1, 3)
    batch_res = execute_batch_mt(64, 0xCAFE_BABE_1337_0001, 0x02, 3, num_threads=4)
    cargo_proc = subprocess.run(
        ["cargo", "test"],
        cwd=str(CONCORDIA_ROOT / "rust_core"),
        env={**os.environ, "RUSTFLAGS": "-D warnings"},
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return json.dumps(
        {
            "manifest_status": manifest["status"],
            "file_count": manifest["file_count"],
            "slot_m61_hash": slot_res["m61_hash"],
            "slot_tau_verdict": slot_res["tau_verdict"],
            "batch_ok_count": batch_res["ok_count"],
            "batch_unique_slots": batch_res["unique_slots"],
            "cargo_test_exit": cargo_proc.returncode,
        },
        indent=2,
    )


def inspect_binary_with_rea(binary_path: str = "") -> str:
    """Inspect a native ELF or shared library export table via REA without executing it.

    Args:
        binary_path: Path to ELF or .so artifact (defaults to libconcordia_rs.so).
    """
    target = (
        Path(binary_path)
        if binary_path
        else (CONCORDIA_ROOT / "rust_core" / "target" / "release" / "libconcordia_rs.so")
    )
    if not target.is_absolute():
        target = REPO_ROOT / target
    proc = subprocess.run(
        ["npx", "-y", "rea-agents@latest", "inspect-native-exports", str(target), "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if proc.returncode != 0:
        return json.dumps({"error": proc.stderr.strip() or proc.stdout.strip()})
    data = json.loads(proc.stdout)
    norm = data.get("normalized_result", {})
    return json.dumps(
        {
            "evidence_id": data.get("evidence_id"),
            "artifact": norm.get("artifact", {}),
            "exports": [e.get("name") for e in norm.get("exports", [])],
        },
        indent=2,
    )


def query_autopoet_constructs(query: str = "") -> str:
    """Query the AutoPoET construct graph and Nest census metadata.

    Args:
        query: Optional substring to filter construct node IDs.
    """
    summary = get_construct_graph_summary()
    constructs_path = REPO_ROOT / "2026-11-16-launch" / "graphmap" / "constructs.json"
    nodes: list[dict[str, Any]] = []
    if constructs_path.exists():
        raw_nodes = json.loads(constructs_path.read_text(encoding="utf-8")).get("graph", {}).get("nodes", [])
        q = query.strip().lower()
        nodes = [n for n in raw_nodes if not q or q in json.dumps(n).lower()][:25]
    return json.dumps({"summary": summary, "matching_nodes": nodes}, indent=2)


@hooks.pre_tool_call_decide
async def zero_float_pre_tool_guard(data: types.ToolCall) -> types.HookResult:
    args = data.args if isinstance(data.args, dict) else {}
    target = str(args.get("TargetFile") or args.get("file_path") or args.get("path") or "")
    content = str(
        args.get("CodeContent")
        or args.get("ReplacementContent")
        or args.get("content")
        or ""
    )
    if target and content:
        allowed, reason = check_zero_float_containment(target, content)
        if not allowed:
            return types.HookResult(allow=False, message=reason)
    return types.HookResult(allow=True)


@hooks.post_tool_call
async def audit_post_tool_call(data: Any) -> None:
    tool_name = getattr(data, "name", None) or str(type(data).__name__)
    AUDIT_LOG.append(
        {
            "tool": str(tool_name),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }
    )


def _load_berth_excerpt(filename: str, max_chars: int = 800) -> str:
    path = BERTHS_DIR / filename
    if not path.exists():
        return f"Berth specification {filename} for AutoPoET Nest II."
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def load_nest_subagents() -> list[types.SubagentConfig]:
    specs = [
        ("registrar", "Collates provenance, manifest digests, and hub records without inventing content.", "registrar.md"),
        ("red_team", "Falsifies zero-float claims and attacks weak verification boundaries.", "red-team.md"),
        ("blue_team", "Defends verified deterministic mechanics with concrete execution receipts.", "blue-team.md"),
        ("manager", "Coordinates Nest II technology and orchestration reviews.", "manager.md"),
        ("executive", "Topographical networking and memory architecture oversight (red-teamed first).", "executive.md"),
        ("scholar", "Domain scholarship across discrete lattice, SECDED, and IPv6/networking.", "scholar.md"),
    ]
    subagents: list[types.SubagentConfig] = []
    for name, desc, md_file in specs:
        subagents.append(
            types.SubagentConfig(
                name=name,
                description=desc,
                system_instructions=_load_berth_excerpt(md_file),
                capabilities=types.SubagentCapabilities(
                    agent_behavior=types.AgentBehavior.AUTONOMOUS,
                    enabled_tools=[types.BuiltinTools.VIEW_FILE, types.BuiltinTools.LIST_DIR],
                ),
            )
        )
    return subagents


def build_nest_agent_config(
    model: str | None = None,
    max_model_calls: int = 4,
    max_tool_calls: int = 6,
) -> LocalAgentConfig:
    nest_meta = {}
    nest_json = NEST_DIR / "nest.json"
    if nest_json.exists():
        nest_meta = json.loads(nest_json.read_text(encoding="utf-8")).get("census", {})

    subagents = load_nest_subagents()
    return LocalAgentConfig(
        model=model,
        app_data_dir="/tmp/autopoet_agy_data",
        system_instructions=(
            "You are the AutoPoET Concordia Proposer-Evaluator Supervisor operating over Nest geometry "
            f"(census={json.dumps(nest_meta)}). Enforce strict zero-float containment across the Air Gap. "
            "Always run evaluate_concordia_c_core and run_concordia_rust_and_ffi_gates before issuing "
            "a structured ConcordiaAuditDecision verdict."
        ),
        tools=[
            evaluate_concordia_c_core,
            run_concordia_rust_and_ffi_gates,
            inspect_binary_with_rea,
            query_autopoet_constructs,
        ],
        subagents=subagents,
        hooks=[zero_float_pre_tool_guard, audit_post_tool_call],
        policies=[policy.allow_all()],
        capabilities=types.CapabilitiesConfig(
            enable_subagents=True,
            max_subagent_depth=2,
            allowed_subagents=[sa.name for sa in subagents],
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
        ),
        budget_config=types.BudgetConfig(
            max_model_calls=max_model_calls,
            max_tool_calls=max_tool_calls,
            max_total_tokens=120_000,
        ),
        response_schema=ConcordiaAuditDecision,
    )


def _run_airgap_audit_with_gemini_bearer(api_key: str) -> dict[str, Any]:
    alpha_raw = json.loads(evaluate_concordia_c_core())
    ffi_raw = json.loads(run_concordia_rust_and_ffi_gates())
    rea_raw = json.loads(inspect_binary_with_rea())

    evidence_bundle = {
        "alphaevolve_c_gate": {
            "stage_reached": alpha_raw.get("stage_reached"),
            "fpu_opcode_hits": alpha_raw.get("fpu_opcode_hits"),
            "softfloat_symbol_hits": alpha_raw.get("softfloat_symbol_hits"),
            "passed_checks": alpha_raw.get("passed_checks"),
            "total_checks": alpha_raw.get("total_checks"),
            "combined_score": alpha_raw.get("combined_score"),
            "elf_sha256": alpha_raw.get("elf_sha256"),
        },
        "rust_and_ffi_gates": ffi_raw,
        "rea_native_exports": rea_raw,
    }

    system_msg = (
        "You are the AutoPoET Concordia Air-Gap Supervisor. Given the exact deterministic "
        "verifier receipts below, emit strict JSON conforming to ConcordiaAuditDecision: "
        '{"verdict": str, "fpu_opcode_hits": int, "checks_passed": int, "checks_total": int, '
        '"summary": str, "recommended_actions": [str, ...]}. '
        "Preserve exact integer counts from alphaevolve_c_gate."
    )
    resp = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": "gemini-4-hydrogen",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": json.dumps(evidence_bundle, indent=2)},
            ],
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    raw_content = resp.json()["choices"][0]["message"]["content"]
    validated = ConcordiaAuditDecision.model_validate_json(raw_content)
    return {
        "structured_output": validated.model_dump(),
        "airgap_receipts": evidence_bundle,
    }


async def run_audit_once(output_path: Path | None = None, model: str | None = None) -> dict[str, Any]:
    config = build_nest_agent_config(model=model)
    prompt = (
        "Run a single air-gapped Concordia verification audit: invoke `evaluate_concordia_c_core` "
        "and `run_concordia_rust_and_ffi_gates`, then return the structured `ConcordiaAuditDecision`."
    )
    receipt: dict[str, Any]
    try:
        async with Agent(config=config) as agent:
            response = await asyncio.wait_for(agent.chat(prompt), timeout=30.0)
            structured = await response.structured_output()
            if structured is None:
                raise RuntimeError("Empty structured output from local Antigravity Agent")
            receipt = {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "transport": "google_antigravity_sdk",
                "stop_reason": str(getattr(response, "stop_reason", "")),
                "structured_output": structured,
                "hook_audit_count": len(AUDIT_LOG),
            }
    except Exception as exc:
        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            raise
        fallback = _run_airgap_audit_with_gemini_bearer(api_key)
        receipt = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "transport": "antigravity_airgap_tools+gemini_4_hydrogen_bearer",
            "sdk_auth_note": "GEMINI_API_KEY is proxy-swapped as Bearer; used OpenAI-compatible Gemini 4 endpoint for live verdict",
            "sdk_trigger_error": type(exc).__name__,
            **fallback,
            "hook_audit_count": len(AUDIT_LOG),
        }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run AutoPoET Nest Concordia Air-Gap Agent")
    parser.add_argument("--audit-once", action="store_true", help="Execute a bounded 1-turn live SDK audit")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "docs" / "NEST_AGENT_AUDIT_RECEIPT.json")
    parser.add_argument("--model", type=str, default=None)
    args = parser.parse_args(argv)

    if args.audit_once:
        receipt = asyncio.run(run_audit_once(output_path=args.output, model=args.model))
        print(json.dumps(receipt, indent=2))
        return 0

    cfg = build_nest_agent_config(model=args.model)
    print(json.dumps({"subagents": [s.name for s in cfg.subagents], "tools": len(cfg.tools)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
