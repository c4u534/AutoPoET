"""Independent binary and frontend provenance audit via REA (`rea-agents`)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CONCORDIA_ROOT = REPO_ROOT / "native" / "Antigravity_Concordia_Resources"

KERNEL_SYMBOLS = (
    "c_m61_mul",
    "c_m61_poly_hash",
    "c_secded_parity",
    "c_secded_decode",
    "c_cubesphere_face",
    "c_lattice_expand",
    "c_lattice_contract",
)

X86_FP_OPCODE_RE = re.compile(
    r"\b("
    r"fadd|fsub|fmul|fdiv|fld|fst|fstp|fxch|fcom|fucom|fsqrt|fsin|fcos|fptan|fyl2x|finit|fninit|"
    r"addss|subss|mulss|divss|sqrtss|maxss|minss|rcpss|rsqrtss|"
    r"addsd|subsd|mulsd|divsd|sqrtsd|maxsd|minsd|"
    r"addps|subps|mulps|divps|sqrtps|addpd|subpd|mulpd|divpd|sqrtpd|"
    r"movss|movsd|movaps|movups|movapd|movupd|"
    r"cvtsi2ss|cvtsi2sd|cvtss2si|cvtsd2si|cvttss2si|cvttsd2si|cvtss2sd|cvtsd2ss|"
    r"ucomiss|ucomisd|comiss|comisd|"
    r"vadd[a-z0-9]*|vsub[a-z0-9]*|vmul[a-z0-9]*|vdiv[a-z0-9]*|vsqrt[a-z0-9]*|"
    r"vfmadd[a-z0-9]*|vfmsub[a-z0-9]*|vcvt[a-z0-9]*|vmovss|vmovsd|vucomis[sd]|vcomis[sd]"
    r")\b",
    re.IGNORECASE,
)


def _run_rea(args: list[str]) -> dict[str, Any]:
    cmd = ["npx", "-y", "rea-agents@latest", *args, "--json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    raw = proc.stdout.strip() or proc.stderr.strip()
    if not raw:
        return {"returncode": proc.returncode, "error": "empty_rea_output"}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed.setdefault("_returncode", proc.returncode)
            return parsed
        return {"_returncode": proc.returncode, "payload": parsed}
    except json.JSONDecodeError:
        return {"_returncode": proc.returncode, "raw_text": raw[:4000]}


def _scan_disassembly_for_fpu(disasm_stdout: str) -> list[str]:
    hits: list[str] = []
    for line in disasm_stdout.splitlines():
        if ":" not in line or line.rstrip().endswith(":"):
            continue
        parts = line.split("\t")
        insn = parts[-1].strip() if len(parts) >= 2 else line.split(":", 1)[1].strip()
        if not insn:
            continue
        mnemonic = insn.split()[0]
        if X86_FP_OPCODE_RE.fullmatch(mnemonic):
            hits.append(line.strip())
    return hits


def _parse_wasm_sections_and_exports(wasm_path: Path) -> dict[str, Any]:
    data = wasm_path.read_bytes()
    if len(data) < 8 or data[:4] != b"\x00asm":
        return {"valid_magic": False, "bytes": len(data)}
    version = int.from_bytes(data[4:8], "little")
    idx = 8
    sections: list[dict[str, Any]] = []
    exports: list[str] = []

    def read_leb(pos: int) -> tuple[int, int]:
        val = 0
        shift = 0
        while pos < len(data):
            b = data[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        return val, pos

    while idx < len(data):
        sec_id = data[idx]
        idx += 1
        sec_len, idx = read_leb(idx)
        sec_end = min(len(data), idx + sec_len)
        sec_name = None
        if sec_id == 0 and idx < sec_end:
            nlen, npos = read_leb(idx)
            sec_name = data[npos : npos + nlen].decode("utf-8", errors="replace")
        elif sec_id == 7 and idx < sec_end:
            cnt, p = read_leb(idx)
            for _ in range(cnt):
                nlen, p = read_leb(p)
                exports.append(data[p : p + nlen].decode("utf-8", errors="replace"))
                p += nlen
                p += 1  # kind
                _, p = read_leb(p)  # index
        sections.append({"id": sec_id, "bytes": sec_len, "custom_name": sec_name})
        idx = sec_end

    return {
        "valid_magic": True,
        "wasm_version": version,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "sections": sections,
        "exports": exports,
    }


def _save_raw(raw_dir: Path, name: str, payload: dict[str, Any]) -> str:
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"{name}.json"
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target.name


def run_rea_binary_audit(
    output_dir: Path | None = None,
    elf_path: Path | None = None,
    so_path: Path | None = None,
    wasm_path: Path | None = None,
    include_frontend: bool = False,
    frontend_dir: Path | None = None,
) -> dict[str, Any]:
    out_dir = output_dir or (REPO_ROOT / "docs" / "rea_evidence")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "raw"

    elf = elf_path or (CONCORDIA_ROOT / "concordia_zero_float.elf")
    so = so_path or (CONCORDIA_ROOT / "rust_core" / "target" / "release" / "libconcordia_rs.so")
    wasm = wasm_path or (
        CONCORDIA_ROOT
        / "rust_core"
        / "target"
        / "wasm32-unknown-unknown"
        / "release"
        / "concordia_rs.wasm"
    )
    fe_dir = frontend_dir or (REPO_ROOT / "frontend")

    observations: dict[str, Any] = {}
    derivations: dict[str, Any] = {}
    unknowns: list[dict[str, str]] = []
    evidence_ids: dict[str, str] = {}

    # 1. Inspect ELF executable
    if elf.exists():
        elf_exports = _run_rea(["inspect-native-exports", str(elf)])
        elf_notes = _run_rea(["inspect-elf-notes", str(elf)])
        elf_init = _run_rea(["inspect-native-initializers", str(elf)])
        _save_raw(raw_dir, "elf_exports", elf_exports)
        _save_raw(raw_dir, "elf_notes", elf_notes)
        _save_raw(raw_dir, "elf_initializers", elf_init)
        for k, ev in (("elf_exports", elf_exports), ("elf_notes", elf_notes), ("elf_init", elf_init)):
            if "evidence_id" in ev:
                evidence_ids[k] = ev["evidence_id"]

        build_ids = [
            e.get("gnu", {}).get("build_id_hex")
            for e in elf_notes.get("normalized_result", {}).get("entries", [])
            if isinstance(e.get("gnu"), dict) and e["gnu"].get("build_id_hex")
        ]
        observations["concordia_zero_float_elf"] = {
            "path": str(elf),
            "bytes": elf.stat().st_size,
            "sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
            "exported_symbol_names": [
                x.get("name") for x in elf_exports.get("normalized_result", {}).get("exports", [])
            ],
            "gnu_build_id": build_ids[0] if build_ids else None,
            "note_entries": len(elf_notes.get("normalized_result", {}).get("entries", [])),
        }

        symbol_disasm_hits: dict[str, list[str]] = {}
        total_fpu_hits = 0
        for sym in KERNEL_SYMBOLS:
            ev = _run_rea(["inspect-with-objdump", str(elf), "disassemble", "--symbol", sym])
            _save_raw(raw_dir, f"elf_objdump_{sym}", ev)
            if "evidence_id" in ev:
                evidence_ids[f"elf_objdump_{sym}"] = ev["evidence_id"]
            stdout = ev.get("normalized_result", {}).get("stdout", "")
            hits = _scan_disassembly_for_fpu(stdout)
            symbol_disasm_hits[sym] = hits
            total_fpu_hits += len(hits)

        derivations["zero_fpu_objdump_gate"] = {
            "symbols_audited": list(KERNEL_SYMBOLS),
            "fpu_opcode_hits": total_fpu_hits,
            "per_symbol_hits": {k: len(v) for k, v in symbol_disasm_hits.items()},
            "passed": total_fpu_hits == 0 and len(symbol_disasm_hits) == len(KERNEL_SYMBOLS),
        }

    # 2. Inspect Rust shared library
    if so.exists():
        so_exports = _run_rea(["inspect-native-exports", str(so)])
        so_notes = _run_rea(["inspect-elf-notes", str(so)])
        so_init = _run_rea(["inspect-native-initializers", str(so)])
        so_rust = _run_rea(["inspect-rust-binary", str(so)])
        _save_raw(raw_dir, "so_exports", so_exports)
        _save_raw(raw_dir, "so_notes", so_notes)
        _save_raw(raw_dir, "so_initializers", so_init)
        _save_raw(raw_dir, "so_rust_binary", so_rust)
        for k, ev in (
            ("so_exports", so_exports),
            ("so_notes", so_notes),
            ("so_init", so_init),
            ("so_rust", so_rust),
        ):
            if "evidence_id" in ev:
                evidence_ids[k] = ev["evidence_id"]

        so_build_ids = [
            e.get("gnu", {}).get("build_id_hex")
            for e in so_notes.get("normalized_result", {}).get("entries", [])
            if isinstance(e.get("gnu"), dict) and e["gnu"].get("build_id_hex")
        ]
        rust_norm = so_rust.get("normalized_result", {})
        rustc_hashes = [
            h.get("hash") for h in rust_norm.get("rustc_commit", {}).get("hashes", []) if h.get("hash")
        ]
        auditable_meta = rust_norm.get("auditable_metadata")
        observations["libconcordia_rs_so"] = {
            "path": str(so),
            "bytes": so.stat().st_size,
            "sha256": hashlib.sha256(so.read_bytes()).hexdigest(),
            "exported_symbol_names": [
                x.get("name") for x in so_exports.get("normalized_result", {}).get("exports", [])
            ],
            "gnu_build_id": so_build_ids[0] if so_build_ids else None,
            "rustc_inferred_commits": rustc_hashes,
            "auditable_dep_v0_present": auditable_meta is not None,
        }
        if auditable_meta is None:
            unknowns.append(
                {
                    "artifact": "libconcordia_rs.so",
                    "aspect": "rust_dependencies",
                    "reason": "No .dep-v0 cargo-auditable section embedded; dependency list remains unrecorded in ELF.",
                }
            )

    # 3. Inspect WASM core module
    if wasm.exists():
        wasm_struct = _parse_wasm_sections_and_exports(wasm)
        wasm_rust = _run_rea(["inspect-rust-binary", str(wasm)])
        _save_raw(raw_dir, "wasm_rust_binary", wasm_rust)
        if "evidence_id" in wasm_rust:
            evidence_ids["wasm_rust"] = wasm_rust["evidence_id"]

        wabt_dir = os.environ.get("REA_WABT_BIN_DIRECTORY", "")
        wasm_rea_wabt: dict[str, Any]
        if wabt_dir and Path(wabt_dir).is_absolute():
            wasm_rea_wabt = _run_rea(["inspect-wasm-artifact", str(wasm)])
            _save_raw(raw_dir, "wasm_wabt_artifact", wasm_rea_wabt)
            if "evidence_id" in wasm_rea_wabt:
                evidence_ids["wasm_wabt"] = wasm_rea_wabt["evidence_id"]
        else:
            wasm_rea_wabt = {
                "status": "capability_unavailable",
                "reason": "REA_WABT_BIN_DIRECTORY not set with WABT >=1.0.42 <1.1.0",
            }
            unknowns.append(
                {
                    "artifact": "concordia_rs.wasm",
                    "aspect": "wat_disassembly",
                    "reason": "WABT >=1.0.42 <1.1.0 not configured via REA_WABT_BIN_DIRECTORY; section/export table parsed directly from binary WASM.",
                }
            )

        observations["concordia_rs_wasm"] = {
            "path": str(wasm),
            **wasm_struct,
            "rea_wabt_status": wasm_rea_wabt.get("status", "ok"),
        }

    # 4. Optional frontend static JS analysis
    if include_frontend and fe_dir.exists():
        fe_ev = _run_rea(["analyze-javascript-application", str(fe_dir), "--detail", "complete"])
        _save_raw(raw_dir, "frontend_js_analysis", fe_ev)
        if "evidence_id" in fe_ev:
            evidence_ids["frontend_js"] = fe_ev["evidence_id"]
        fe_norm = fe_ev.get("normalized_result", {})
        observations["frontend_javascript"] = {
            "path": str(fe_dir),
            "status": "ok" if "evidence_id" in fe_ev else "partial_or_error",
            "module_count": len(fe_norm.get("modules", [])) if isinstance(fe_norm, dict) else 0,
            "evidence_id": fe_ev.get("evidence_id"),
            "raw_keys": sorted(fe_norm.keys()) if isinstance(fe_norm, dict) else [],
        }

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tool": "rea-agents@latest",
        "evidence_ids": evidence_ids,
        "observations": observations,
        "derivations": derivations,
        "unknowns": unknowns,
    }
    (out_dir / "REA_PROVENANCE_SUMMARY.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run REA binary & JS provenance audit on Concordia/AutoPoET")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "docs" / "rea_evidence")
    parser.add_argument("--include-frontend", action="store_true")
    args = parser.parse_args(argv)

    summary = run_rea_binary_audit(
        output_dir=args.output_dir,
        include_frontend=args.include_frontend,
    )
    print(
        json.dumps(
            {
                "evidence_count": len(summary["evidence_ids"]),
                "zero_fpu_gate": summary["derivations"].get("zero_fpu_objdump_gate", {}),
                "so_exports": summary["observations"].get("libconcordia_rs_so", {}).get("exported_symbol_names", []),
                "wasm_exports": summary["observations"].get("concordia_rs_wasm", {}).get("exports", []),
                "unknown_count": len(summary["unknowns"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
