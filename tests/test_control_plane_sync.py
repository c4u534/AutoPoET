import json
from pathlib import Path

from scripts.sync_control_plane import (
    build_control_plane_report,
    collect_branch_inventory,
)


def test_collect_branch_inventory_finds_all_12_branches():
    inventory = collect_branch_inventory()
    by_name = {item["name"]: item for item in inventory["branches"]}
    assert len(by_name) >= 12
    assert "main" in by_name
    assert "$$AutoPoET" in by_name
    assert "Instruction-Sets" in by_name
    stub_names = set(inventory["identical_stub_branches"]["branches"])
    assert stub_names == {
        "HyperProcessor",
        "Pattern-Processor",
        "QuantuMetric1",
        "QuantuMetric-2",
        "Sim0-000",
        "ToBeBubbled",
    }
    assert inventory["identical_stub_branches"]["commit_prefix"] == "d509c4f"


def test_build_control_plane_report_dry_run_writes_valid_json(tmp_path: Path):
    report = build_control_plane_report(output_dir=tmp_path, run_evaluator=False)
    for key in ("manifest", "branches", "alphaevolve", "nest_census", "generated_at_utc"):
        assert key in report
    report_path = tmp_path / "CONCORDIA_CONTROL_PLANE_REPORT.json"
    manifest_path = tmp_path / "BRANCH_RECONCILIATION_MANIFEST.json"
    assert report_path.exists()
    assert manifest_path.exists()
    parsed = json.loads(report_path.read_text(encoding="utf-8"))
    assert parsed["manifest"]["file_count"] == 33
