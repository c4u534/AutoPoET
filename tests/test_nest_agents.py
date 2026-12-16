import json

from google.antigravity import LocalAgentConfig

from agents.nest_orchestrator import (
    ConcordiaAuditDecision,
    build_nest_agent_config,
    check_zero_float_containment,
    evaluate_concordia_c_core,
)
from agents.notebook_triage import (
    build_triage_questions,
    extract_notebook_digest,
    normalize_bearer_triage_payload,
)
from backend.concordia_bridge import CONCORDIA_ROOT, REPO_ROOT


def test_zero_float_containment_guard_blocks_float_writes_to_native_core():
    allowed, reason = check_zero_float_containment(
        "native/Antigravity_Concordia_Resources/c_core/concordia_core.c",
        "double x = 1.5;",
    )
    assert allowed is False
    assert "float" in reason.lower() or "double" in reason.lower()

    allowed_rs, _ = check_zero_float_containment(
        "native/Antigravity_Concordia_Resources/rust_core/src/lib.rs",
        "let val: f64 = 0.0;",
    )
    assert allowed_rs is False

    allowed_math, _ = check_zero_float_containment(
        "native/Antigravity_Concordia_Resources/c_core/test.c",
        "#include <math.h>",
    )
    assert allowed_math is False

    ok_c, _ = check_zero_float_containment(
        "native/Antigravity_Concordia_Resources/c_core/concordia_core.c",
        "uint64_t x = 42ULL;",
    )
    assert ok_c is True

    ok_doc, _ = check_zero_float_containment(
        "docs/notes.md",
        "IEEE-754 float and double are banned in c_core.",
    )
    assert ok_doc is True


def test_evaluate_concordia_c_core_tool_returns_pass_all_gates():
    out = evaluate_concordia_c_core(str(CONCORDIA_ROOT / "c_core" / "concordia_core.c"))
    parsed = json.loads(out)
    assert parsed["stage_reached"] == "PASS_ALL_GATES"
    assert parsed["fpu_opcode_hits"] == 0
    assert parsed["softfloat_symbol_hits"] == 0
    assert parsed["passed_checks"] == 7861


def test_build_nest_agent_config_loads_berths_subagents_tools_and_budgets():
    cfg = build_nest_agent_config()
    assert isinstance(cfg, LocalAgentConfig)
    assert cfg.model is None
    assert cfg.capabilities.max_subagent_depth == 2
    assert cfg.budget_config is not None
    assert cfg.budget_config.max_model_calls == 4
    assert cfg.budget_config.max_tool_calls == 6
    schema = (
        json.loads(cfg.response_schema)
        if isinstance(cfg.response_schema, str)
        else cfg.response_schema
    )
    assert schema["title"] == "ConcordiaAuditDecision"
    assert {"verdict", "fpu_opcode_hits", "checks_passed", "checks_total"}.issubset(
        schema["properties"].keys()
    )
    subagent_names = {sa.name for sa in cfg.subagents}
    assert {"registrar", "red_team", "blue_team", "manager", "executive", "scholar"}.issubset(
        subagent_names
    )
    assert len(cfg.tools) >= 4
    assert len(cfg.hooks) >= 2


def test_notebook_triage_builds_valid_decisions_request_and_parses_result():
    nb_path = REPO_ROOT / "ConcordiaProofing&PatternProcessMemRay.ipynb"
    digest = extract_notebook_digest(nb_path)
    assert digest["name"] == nb_path.name
    assert digest["total_cells"] >= 1
    assert len(digest["digest_text"]) > 20

    questions = build_triage_questions()
    assert questions["has_substantive_logic"]["type"] == "noul"
    assert questions["category"]["type"] == "choice"
    keys = list(questions["category"]["criteria"].keys())
    assert keys == sorted(keys)
    assert set(keys) == {
        "native_kernel_candidate",
        "orchestrator_or_agent",
        "research_or_notes",
        "stub_or_archive",
    }


def test_normalize_bearer_triage_payload_validates_noul_and_choice():
    raw = json.dumps(
        {
            "has_substantive_logic": {"noul": 0.94, "confidence": 0.94},
            "category": {
                "choice": "native_kernel_candidate",
                "confidence": 0.91,
                "probabilities": {
                    "native_kernel_candidate": 0.91,
                    "orchestrator_or_agent": 0.05,
                    "research_or_notes": 0.03,
                    "stub_or_archive": 0.01,
                },
            },
        }
    )
    parsed = normalize_bearer_triage_payload(raw)
    assert parsed["has_substantive_logic"]["type"] == "noul"
    assert parsed["has_substantive_logic"]["noul"] == 0.94
    assert parsed["category"]["type"] == "choice"
    assert parsed["category"]["choice"] == "native_kernel_candidate"
    assert sorted(parsed["category"]["probabilities"].keys()) == [
        "native_kernel_candidate",
        "orchestrator_or_agent",
        "research_or_notes",
        "stub_or_archive",
    ]

