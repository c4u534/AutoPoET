import hashlib
import json
from pathlib import Path

from backend.concordia_bridge import CONCORDIA_ROOT
from scripts.run_rea_provenance import run_rea_binary_audit


def test_audit_binary_exports_and_notes_verifies_concordia_symbols(tmp_path: Path):
    elf_path = CONCORDIA_ROOT / "concordia_zero_float.elf"
    so_path = CONCORDIA_ROOT / "rust_core" / "target" / "release" / "libconcordia_rs.so"
    wasm_path = (
        CONCORDIA_ROOT
        / "rust_core"
        / "target"
        / "wasm32-unknown-unknown"
        / "release"
        / "concordia_rs.wasm"
    )

    summary = run_rea_binary_audit(
        output_dir=tmp_path,
        elf_path=elf_path,
        so_path=so_path,
        wasm_path=wasm_path,
        include_frontend=False,
    )

    so_exports = summary["observations"]["libconcordia_rs_so"]["exported_symbol_names"]
    for sym in ("concordia_process_slot", "concordia_process_batch_mt", "concordia_reset_pool"):
        assert sym in so_exports

    expected_elf_sha = hashlib.sha256(elf_path.read_bytes()).hexdigest()
    expected_so_sha = hashlib.sha256(so_path.read_bytes()).hexdigest()
    assert summary["observations"]["concordia_zero_float_elf"]["sha256"] == expected_elf_sha
    assert summary["observations"]["libconcordia_rs_so"]["sha256"] == expected_so_sha

    assert summary["derivations"]["zero_fpu_objdump_gate"]["fpu_opcode_hits"] == 0
    assert summary["derivations"]["zero_fpu_objdump_gate"]["passed"] is True
    assert isinstance(summary["unknowns"], list) and len(summary["unknowns"]) >= 1

    saved = json.loads((tmp_path / "REA_PROVENANCE_SUMMARY.json").read_text(encoding="utf-8"))
    assert saved["observations"]["libconcordia_rs_so"]["sha256"] == expected_so_sha
