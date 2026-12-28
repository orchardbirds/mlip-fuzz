"""End-to-end tests for CLI commands, differential oracle, and scorecard merging."""

from __future__ import annotations

import json
from pathlib import Path

from mlip_fuzz.cli import main
from mlip_fuzz.scorecard import merge_reports


def test_cli_list_models_and_emt_audit(tmp_path: Path):
    assert main(["list-models"]) == 0

    rc = main([
        "audit",
        "--models",
        "emt,lj",
        "--oracles",
        "representation,conservation,locality,differential",
        "--subset",
        "emt",
        "--out",
        str(tmp_path),
    ])
    # Differential between EMT and generic LJ is expected to flag differences (rc == 1),
    # while both calculators must produce zero ERRORs and valid JSON/MD artifacts.
    audit_dirs = list(tmp_path.glob("audit_*"))
    assert len(audit_dirs) == 1
    report_json = audit_dirs[0] / "report.json"
    report_md = audit_dirs[0] / "report.md"
    assert report_json.is_file()
    assert report_md.is_file()

    data = json.loads(report_json.read_text())
    assert data["summary"]["ERROR"] == 0
    assert any(f["oracle"] == "differential" for f in data["findings"])

    # Verify scorecard merger CLI works on generated report.json
    out_md = tmp_path / "merged_scorecard.md"
    out_json = tmp_path / "merged_scorecard.json"
    assert main(["scorecard", str(report_json), "--out-md", str(out_md), "--out-json", str(out_json)]) == 0
    text = out_md.read_text()
    assert "Cross-Ecosystem uMLIP Physical Invariants" in text
    assert "`emt`" in text
    assert "`lj`" in text
    assert out_json.is_file()
    assert rc in {0, 1}


def test_merge_reports_deduplicates_models(tmp_path: Path):
    r1 = tmp_path / "r1.json"
    r2 = tmp_path / "r2.json"
    payload = {
        "models": ["emt"],
        "findings": [
            {
                "oracle": "locality",
                "check": "spectator_force_coupling",
                "model": "emt",
                "structure": "Cu-Au",
                "status": "PASS",
                "metric_name": "max_dF_vacuum_60A",
                "metric_value": 0.0,
                "threshold": 1e-3,
                "units": "eV/A",
                "details": {},
                "reproducer_file": None,
            }
        ],
    }
    r1.write_text(json.dumps(payload))
    r2.write_text(json.dumps(payload))

    out_md = tmp_path / "score.md"
    md = merge_reports([r1, r2], out_md=out_md)
    assert "Models Audited (1)" in md
