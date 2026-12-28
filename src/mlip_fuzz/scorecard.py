"""Unified cross-ecosystem scorecard aggregator across multiple mlip-fuzz audit runs."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
from typing import Any


ORACLE_ORDER = ["representation", "conservation", "symmetry", "dissociation", "locality", "differential"]


def _format_cell(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "—"
    n_pass = sum(1 for f in findings if f["status"] == "PASS")
    n_warn = sum(1 for f in findings if f["status"] == "WARN")
    n_fail = sum(1 for f in findings if f["status"] == "FAIL")
    n_err = sum(1 for f in findings if f["status"] == "ERROR")
    if n_err > 0:
        return f"ERR({n_err}) / {n_fail}F"
    if n_fail > 0:
        return f"**{n_fail} FAIL** ({n_pass}P/{n_warn}W)"
    if n_warn > 0:
        return f"{n_warn} WARN ({n_pass}P)"
    return f"{n_pass}/{n_pass} PASS"


def _worst_metric(findings: list[dict[str, Any]], check: str | None = None) -> str:
    sub = [f for f in findings if (check is None or f["check"] == check) and f["metric_value"] is not None]
    if not sub:
        return "—"
    worst = max(sub, key=lambda x: float(x["metric_value"]))
    val = float(worst["metric_value"])
    units = worst.get("units", "")
    tag = "FAIL" if worst["status"] == "FAIL" else ("WARN" if worst["status"] == "WARN" else "ok")
    return f"{val:.4g} {units} ({tag})".strip()


def merge_reports(report_paths: list[Path], out_md: Path, out_json: Path | None = None) -> str:
    """Merge multiple report.json files into a unified cross-ecosystem scorecard."""
    all_findings: list[dict[str, Any]] = []
    models_seen: list[str] = []
    sources: list[str] = []

    for p in report_paths:
        data = json.loads(p.read_text())
        sources.append(str(p))
        for m in data.get("models", []):
            if m not in models_seen:
                models_seen.append(m)
        all_findings.extend(data.get("findings", []))

    # Single-model oracles vs differential
    single_oracles = [o for o in ORACLE_ORDER if o != "differential"]
    by_model_oracle: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    diff_findings: list[dict[str, Any]] = []

    for f in all_findings:
        if f["oracle"] == "differential":
            diff_findings.append(f)
        else:
            by_model_oracle[(f["model"], f["oracle"])].append(f)

    lines = [
        "# Cross-Ecosystem uMLIP Physical Invariants & Nearsightedness Scorecard",
        "",
        f"- **Models Audited ({len(models_seen)}):** {', '.join(models_seen)}",
        f"- **Total Individual Checks:** {len(all_findings)}",
        "- **Zero-DFT Oracles:** `representation`, `conservation`, `symmetry`, `dissociation`, `locality`, `differential`",
        "",
        "## 1. High-Level Pass/Fail Matrix (Single-Model Physical Oracles)",
        "",
        "| Model | Representation | Conservation | Symmetry | Dissociation | Locality | Total FAIL |",
        "|---|---|---|---|---|---|---:|",
    ]

    for m in models_seen:
        cells = [_format_cell(by_model_oracle[(m, o)]) for o in single_oracles]
        total_fail = sum(
            1 for o in single_oracles for f in by_model_oracle[(m, o)] if f["status"] == "FAIL"
        )
        lines.append(f"| `{m}` | {' | '.join(cells)} | **{total_fail}** |")

    lines.extend([
        "",
        "## 2. Worst-Case Physical Violation Magnitudes by Model",
        "",
        "| Model | Max SE(3)/Cell `|ΔF|` | Max `F` vs FD | Max `σ` vs FD | Far-Field Additivity (`16 Å`) | 60 Å Vacuum Force Leak | `1/N` Repulsion Dilution | Symmetry Erased? |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ])

    for m in models_seen:
        rep_f = by_model_oracle[(m, "representation")]
        cons_f = by_model_oracle[(m, "conservation")]
        diss_f = by_model_oracle[(m, "dissociation")]
        loc_f = by_model_oracle[(m, "locality")]
        sym_f = by_model_oracle[(m, "symmetry")]

        erased = [
            f"{f['structure']} ({f['details'].get('sg_before')} -> {f['details'].get('sg_after')})"
            for f in sym_f
            if f["check"] == "relaxation_symmetry_preservation" and f["details"].get("symmetry_erased")
        ]
        erased_str = ", ".join(erased) if erased else "None"

        lines.append(
            f"| `{m}` "
            f"| {_worst_metric(rep_f)} "
            f"| {_worst_metric(cons_f, 'fd_force_consistency')} "
            f"| {_worst_metric(cons_f, 'fd_stress_consistency')} "
            f"| {_worst_metric(diss_f, 'size_consistency_far_field')} "
            f"| {_worst_metric(loc_f, 'spectator_force_coupling')} "
            f"| {_worst_metric(loc_f, 'short_range_repulsion_dilution')} "
            f"| {erased_str} |"
        )

    # Top failures table
    failures = [f for f in all_findings if f["status"] in {"FAIL", "ERROR"} and f["oracle"] != "differential"]
    lines.extend([
        "",
        f"## 3. All Single-Model Failures & Errors ({len(failures)})",
        "",
        "| Model | Oracle | Structure | Check | Status | Metric | Details |",
        "|---|---|---|---|---|---:|---|",
    ])
    for f in failures:
        val = f"{f['metric_value']:.5g} {f['units']}" if f["metric_value"] is not None else "—"
        lines.append(
            f"| `{f['model']}` | {f['oracle']} | {f['structure']} | {f['check']} | **{f['status']}** | {val} | `{json.dumps(f['details'])}` |"
        )

    if diff_findings:
        top_diff = sorted(
            [f for f in diff_findings if f["metric_value"] is not None],
            key=lambda x: float(x["metric_value"]),
            reverse=True,
        )[:15]
        lines.extend([
            "",
            "## 4. Top Cross-Model Differential Force Disagreements",
            "",
            "| Model Pair | Structure | Status | Max `|ΔF|` (eV/Å) | RMSE `|ΔF|` (eV/Å) | Max `|Δσ|` (GPa) |",
            "|---|---|---|---:|---:|---:|",
        ])
        for f in top_diff:
            d = f["details"]
            lines.append(
                f"| `{f['model']}` | {f['structure']} | {f['status']} | "
                f"{d.get('force_max_eV_per_A', '—')} | {d.get('force_rmse_eV_per_A', '—')} | {d.get('stress_max_GPa', '—')} |"
            )

    md = "\n".join(lines) + "\n"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md)

    if out_json is not None:
        out_json.write_text(
            json.dumps(
                {"sources": sources, "models": models_seen, "findings": all_findings},
                indent=2,
            )
        )
    return md
