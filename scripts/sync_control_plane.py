"""AutoPoET Control Plane Sync & Branch Inventory Reconciliation."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.concordia_bridge import (  # noqa: E402
    CONCORDIA_ROOT,
    get_construct_graph_summary,
    get_manifest_status,
    get_nest_census,
)

DEFAULT_SHEET_ID = "1GRJmu3qd_0kmmDcYTV-nY2zprMQunIOkhvyRPm266JM"
DEFAULT_AUDIT_DOC_ID = "15FYt5bXsVpgW1C1cK_4m-JOldT2oVa18mSD_3h5n9cI"
DEFAULT_DRIVE_FOLDER_ID = "1ZL3E7xWEySRibKK4YiONmDJcf2UPs8bh"


def _run(cmd: list[str], cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def collect_branch_inventory() -> dict[str, Any]:
    proc = _run(
        [
            "git",
            "for-each-ref",
            "--format=%(refname:short)\t%(objectname)\t%(committerdate:iso8601)",
            "refs/remotes/origin",
        ]
    )
    branches: list[dict[str, Any]] = []
    if proc.returncode == 0 and proc.stdout.strip():
        for line in proc.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            ref_name = parts[0]
            if ref_name == "origin/HEAD" or not ref_name.startswith("origin/"):
                continue
            short_name = ref_name[len("origin/") :]
            sha = parts[1]
            date = parts[2] if len(parts) > 2 else ""
            branches.append(
                {
                    "name": short_name,
                    "ref": ref_name,
                    "sha": sha,
                    "sha_short": sha[:7],
                    "committed_at": date,
                }
            )

    if len(branches) < 2:
        gh_proc = _run(
            [
                "gh",
                "api",
                "repos/c4u534/AutoPoET/branches",
                "--jq",
                '.[] | "\\(.name)\\t\\(.commit.sha)"',
            ]
        )
        if gh_proc.returncode == 0 and gh_proc.stdout.strip():
            branches = []
            for line in gh_proc.stdout.splitlines():
                name, sha = line.split("\t", 1)
                branches.append(
                    {
                        "name": name,
                        "ref": f"origin/{name}",
                        "sha": sha,
                        "sha_short": sha[:7],
                        "committed_at": "",
                    }
                )

    branches.sort(key=lambda b: b["name"])
    by_sha: dict[str, list[str]] = defaultdict(list)
    for b in branches:
        by_sha[b["sha"]].append(b["name"])

    identical_groups = [
        {"sha": sha, "commit_prefix": sha[:7], "branches": sorted(names)}
        for sha, names in by_sha.items()
        if len(names) > 1
    ]
    identical_stub = identical_groups[0] if identical_groups else {"sha": "", "commit_prefix": "", "branches": []}

    return {
        "total_remote_branches": len(branches),
        "branches": branches,
        "identical_stub_branches": identical_stub,
        "identical_groups": identical_groups,
    }


def _run_alphaevolve_gate() -> dict[str, Any]:
    evaluator = CONCORDIA_ROOT / "scripts" / "alphaevolve_zero_float_evaluator.py"
    c_core = CONCORDIA_ROOT / "c_core" / "concordia_core.c"
    proc = _run([sys.executable, str(evaluator), str(c_core), "--arch", "x86_64", "--json"])
    if proc.returncode == 0 and proc.stdout.strip():
        return json.loads(proc.stdout)
    return {
        "passed": False,
        "stage_reached": "ERROR",
        "error": proc.stderr.strip() or proc.stdout.strip(),
    }


def build_control_plane_report(
    output_dir: Path | None = None,
    run_evaluator: bool = True,
) -> dict[str, Any]:
    out_dir = output_dir or (REPO_ROOT / "docs")
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = get_manifest_status()
    branches = collect_branch_inventory()
    nest_census = get_nest_census()
    constructs = get_construct_graph_summary()
    alphaevolve = (
        _run_alphaevolve_gate()
        if run_evaluator
        else {
            "status": "SKIPPED_EVALUATOR",
            "note": "run_evaluator=False",
        }
    )

    rea_path = REPO_ROOT / "docs" / "rea_evidence" / "REA_PROVENANCE_SUMMARY.json"
    if rea_path.exists():
        rea_summary = json.loads(rea_path.read_text(encoding="utf-8"))
    else:
        rea_summary = {"status": "NOT_YET_RUN"}

    triage_path = REPO_ROOT / "docs" / "NOTEBOOK_TRIAGE_SAMPLE.json"
    triage_summary = (
        json.loads(triage_path.read_text(encoding="utf-8"))
        if triage_path.exists()
        else {"status": "NOT_YET_RUN"}
    )

    head_sha = _run(["git", "rev-parse", "HEAD"]).stdout.strip()
    head_branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()

    branch_manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "head_branch": head_branch,
        "head_sha": head_sha,
        "reconciliation_policy": "preserve-non-destructive-tags-no-remote-deletes",
        **branches,
    }
    report = {
        "generated_at_utc": branch_manifest["generated_at_utc"],
        "repository": "c4u534/AutoPoET",
        "head_branch": head_branch,
        "head_sha": head_sha,
        "manifest": manifest,
        "branches": branch_manifest,
        "alphaevolve": alphaevolve,
        "rea_provenance": rea_summary,
        "notebook_triage": triage_summary,
        "nest_census": nest_census,
        "constructs_summary": constructs,
    }

    (out_dir / "BRANCH_RECONCILIATION_MANIFEST.json").write_text(
        json.dumps(branch_manifest, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "CONCORDIA_CONTROL_PLANE_REPORT.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def apply_drive_upload(report_dir: Path, folder_id: str = DEFAULT_DRIVE_FOLDER_ID) -> dict[str, Any]:
    uploaded: list[dict[str, str]] = []
    for fname in ("CONCORDIA_CONTROL_PLANE_REPORT.json", "BRANCH_RECONCILIATION_MANIFEST.json"):
        fpath = report_dir / fname
        if fpath.exists():
            proc = _run(["gdrive", "mutate", "upload", str(fpath), "--parent", folder_id])
            uploaded.append(
                {
                    "file": fname,
                    "returncode": str(proc.returncode),
                    "output": proc.stdout.strip() or proc.stderr.strip(),
                }
            )
    return {"drive_folder_id": folder_id, "uploads": uploaded}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AutoPoET <-> Concordia Control Plane Sync")
    parser.add_argument("--dry-run", action="store_true", help="Write local JSON reports without mutating Drive/Sheets/Docs")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "docs")
    parser.add_argument("--skip-evaluator", action="store_true")
    parser.add_argument("--apply-drive", action="store_true")
    args = parser.parse_args(argv)

    report = build_control_plane_report(
        output_dir=args.output_dir,
        run_evaluator=not args.skip_evaluator,
    )
    result: dict[str, Any] = {
        "dry_run": args.dry_run or not args.apply_drive,
        "manifest_status": report["manifest"]["status"],
        "remote_branches": report["branches"]["total_remote_branches"],
        "alphaevolve_stage": report["alphaevolve"].get("stage_reached", report["alphaevolve"].get("status")),
    }
    if args.apply_drive and not args.dry_run:
        result["drive"] = apply_drive_upload(args.output_dir)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
