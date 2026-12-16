"""Calibrated AutoPoET Jupyter notebook triage using Gemini Decisions API (`gemini-decision-1`) with Bearer OpenAI-compat fallback."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from google import genai

REPO_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_NOTEBOOKS = [
    "ConcordiaProofing&PatternProcessMemRay.ipynb",
    "PINE_Honeycomb_Concordia_OS_Harness_v2.ipynb",
    "HiveClusterHarness.ipynb",
    "AutoPoETSim0_000_MI12.ipynb",
    "Yes.ipynb",
]

CATEGORY_KEYS = (
    "native_kernel_candidate",
    "orchestrator_or_agent",
    "research_or_notes",
    "stub_or_archive",
)


def extract_notebook_digest(nb_path: Path, max_preview_chars: int = 2400) -> dict[str, Any]:
    raw = json.loads(nb_path.read_text(encoding="utf-8"))
    cells = raw.get("cells", [])
    code_cells = [c for c in cells if c.get("cell_type") == "code"]
    md_cells = [c for c in cells if c.get("cell_type") == "markdown"]

    imports: list[str] = []
    defs: list[str] = []
    preview_parts: list[str] = []
    non_empty_code_lines = 0

    for idx, cell in enumerate(cells):
        src = cell.get("source", "")
        text = "".join(src) if isinstance(src, list) else str(src)
        if cell.get("cell_type") == "code":
            for line in text.splitlines():
                s = line.strip()
                if s and not s.startswith("#"):
                    non_empty_code_lines += 1
                if s.startswith(("import ", "from ")) and len(imports) < 20:
                    imports.append(s)
                m = re.match(r"^(def|class)\s+([A-Za-z0-9_]+)", s)
                if m and len(defs) < 25:
                    defs.append(f"{m.group(1)} {m.group(2)}")
        if idx < 6 and text.strip():
            preview_parts.append(f"[{cell.get('cell_type')}] {text.strip()[:350]}")

    digest_text = (
        f"Notebook: {nb_path.name}\n"
        f"Total cells: {len(cells)} (code={len(code_cells)}, markdown={len(md_cells)}, "
        f"non_empty_code_lines={non_empty_code_lines})\n"
        f"Imports sample: {imports[:12]}\n"
        f"Definitions sample: {defs[:15]}\n"
        f"Leading cells:\n" + "\n---\n".join(preview_parts)
    )[:max_preview_chars]

    return {
        "name": nb_path.name,
        "bytes": nb_path.stat().st_size,
        "total_cells": len(cells),
        "code_cells": len(code_cells),
        "markdown_cells": len(md_cells),
        "non_empty_code_lines": non_empty_code_lines,
        "imports": imports,
        "definitions": defs,
        "digest_text": digest_text,
    }


def build_triage_questions() -> dict[str, dict[str, Any]]:
    # Keep choice keys sorted alphabetically in UTF-8 order per Decisions API guidance.
    return {
        "has_substantive_logic": {
            "type": "noul",
            "instructions": "Does this notebook contain substantive executable engineering logic rather than only stubs, chat dumps, or notes?",
            "criteria": {
                "true_description": "Contains nontrivial Python/C/Rust algorithms, harnesses, verifiers, or structured pipeline execution.",
                "false_description": "Mostly prose, empty placeholders, trivial print tests, or raw pasted transcripts without real logic.",
            },
        },
        "category": {
            "type": "choice",
            "instructions": "Classify the primary role of this AutoPoET notebook.",
            "criteria": {
                "native_kernel_candidate": "Implements low-level math, C/Rust/FFI/mmap/parity kernels or hardware-level simulation logic.",
                "orchestrator_or_agent": "Implements multi-agent coordination, Colab/cloud harness, MCP/A2A routing, or workflow automation.",
                "research_or_notes": "Contains architectural design exploration, specifications, visualizations, or conceptual derivations.",
                "stub_or_archive": "Minimal boilerplate, broken fragment, duplicate scratchpad, or placeholder artifact.",
            },
        },
    }


def _serialize_answer(ans: Any) -> dict[str, Any]:
    ans_type = getattr(ans, "type", None)
    if ans_type == "noul" or hasattr(ans, "noul"):
        return {
            "type": "noul",
            "noul": getattr(ans, "noul", None),
            "confidence": getattr(ans, "confidence", None),
        }
    return {
        "type": "choice",
        "choice": getattr(ans, "choice", None),
        "confidence": getattr(ans, "confidence", None),
        "probabilities": getattr(ans, "probabilities", None),
    }


def normalize_bearer_triage_payload(raw_json: str) -> dict[str, Any]:
    text = raw_json.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    data = json.loads(text)

    noul_obj = data.get("has_substantive_logic", {})
    noul_val = max(0.01, min(0.99, float(noul_obj.get("noul", 0.5))))
    noul_conf = max(0.0, min(1.0, float(noul_obj.get("confidence", abs(noul_val - 0.5) * 2.0))))

    cat_obj = data.get("category", {})
    raw_probs = cat_obj.get("probabilities", {})
    probs = {k: max(0.0, float(raw_probs.get(k, 0.0))) for k in CATEGORY_KEYS}
    total_p = sum(probs.values())
    if total_p > 0.0:
        probs = {k: round(v / total_p, 4) for k, v in probs.items()}
    else:
        chosen = cat_obj.get("choice", "research_or_notes")
        if chosen not in CATEGORY_KEYS:
            chosen = "research_or_notes"
        probs = {k: (0.85 if k == chosen else 0.05) for k in CATEGORY_KEYS}

    choice = cat_obj.get("choice")
    if choice not in CATEGORY_KEYS:
        choice = max(probs.items(), key=lambda item: item[1])[0]
    cat_conf = max(0.0, min(1.0, float(cat_obj.get("confidence", probs[choice]))))

    return {
        "has_substantive_logic": {
            "type": "noul",
            "noul": round(noul_val, 4),
            "confidence": round(noul_conf, 4),
        },
        "category": {
            "type": "choice",
            "choice": choice,
            "confidence": round(cat_conf, 4),
            "probabilities": probs,
        },
    }


def _triage_via_openai_compat_bearer(digest_text: str, api_key: str) -> dict[str, Any]:
    system_prompt = (
        "Classify the Jupyter notebook digest into JSON matching this exact structure:\n"
        '{"has_substantive_logic": {"noul": <float 0.01..0.99>, "confidence": <float 0..1>}, '
        '"category": {"choice": "<native_kernel_candidate|orchestrator_or_agent|research_or_notes|stub_or_archive>", '
        '"confidence": <float 0..1>, '
        '"probabilities": {"native_kernel_candidate": <float>, "orchestrator_or_agent": <float>, '
        '"research_or_notes": <float>, "stub_or_archive": <float>}}}. '
        "Probabilities must sum to 1.0."
    )
    resp = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": "gemini-4-hydrogen",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": digest_text},
            ],
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return normalize_bearer_triage_payload(content)


def triage_notebooks(
    paths: list[Path],
    output_path: Path | None = None,
) -> dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(http_options={"api_version": "v1beta"})
    questions = build_triage_questions()
    results: list[dict[str, Any]] = []
    transport = "decisions_api_v1beta"
    model_used = "gemini-decision-1"

    for path in paths:
        digest = extract_notebook_digest(path)
        try:
            decision = client.decisions.create(
                model="gemini-decision-1",
                input=digest["digest_text"],
                questions=questions,
            )
            answers = {
                qid: _serialize_answer(ans)
                for qid, ans in (decision.answers or {}).items()
            }
        except Exception as exc:
            msg = str(exc)
            if not api_key or not any(
                tok in msg for tok in ("API_KEY_INVALID", "UNAUTHENTICATED", "API_KEY_SERVICE_BLOCKED", "400", "401")
            ):
                raise
            transport = "openai_compat_bearer_fallback"
            model_used = "gemini-4-hydrogen"
            answers = _triage_via_openai_compat_bearer(digest["digest_text"], api_key)

        results.append(
            {
                "notebook": digest["name"],
                "bytes": digest["bytes"],
                "total_cells": digest["total_cells"],
                "code_cells": digest["code_cells"],
                "non_empty_code_lines": digest["non_empty_code_lines"],
                "definitions_count": len(digest["definitions"]),
                "decisions": answers,
            }
        )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": model_used,
        "transport": transport,
        "count": len(results),
        "results": results,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Triage AutoPoET notebooks using Gemini Decisions API")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "docs" / "NOTEBOOK_TRIAGE_SAMPLE.json")
    args = parser.parse_args(argv)

    selected: list[Path] = []
    for name in DEFAULT_NOTEBOOKS:
        candidate = REPO_ROOT / name
        if candidate.exists():
            selected.append(candidate)
    if len(selected) < args.limit:
        for nb in sorted(REPO_ROOT.glob("*.ipynb")):
            if nb not in selected:
                selected.append(nb)
            if len(selected) >= args.limit:
                break

    payload = triage_notebooks(selected[: args.limit], output_path=args.output)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
