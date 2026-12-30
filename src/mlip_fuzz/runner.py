"""Audit orchestrator, JSON/Markdown report writer, and reproducer export."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np
from ase.calculators.calculator import Calculator
from ase.io import read as ase_read

from mlip_fuzz.calculators import load_calculator, load_custom_calculator
from mlip_fuzz.oracles.conservation import run_conservation_oracle
from mlip_fuzz.oracles.differential import run_differential_oracle
from mlip_fuzz.oracles.dissociation import run_dissociation_oracle
from mlip_fuzz.oracles.locality import run_locality_oracle
from mlip_fuzz.oracles.representation import run_representation_oracle
from mlip_fuzz.oracles.symmetry import run_symmetry_oracle
from mlip_fuzz.seeds import get_dimer_pairs, get_rattled_variants, get_seed_crystals
from mlip_fuzz.types import AuditReport

ALL_ORACLES = ["representation", "conservation", "dissociation", "symmetry", "locality", "differential"]


def _load_custom_structures(path: Path) -> dict[str, object]:
    out = {}
    if path.is_file():
        frames = ase_read(str(path), index=":")
        for i, atoms in enumerate(frames):
            out[f"{path.stem}_{i}"] = atoms
    elif path.is_dir():
        for ext in ("*.cif", "*.extxyz", "*.xyz", "*.vasp", "*.poscar"):
            for fp in sorted(path.glob(ext)):
                frames = ase_read(str(fp), index=":")
                if len(frames) == 1:
                    out[fp.stem] = frames[0]
                else:
                    for i, atoms in enumerate(frames):
                        out[f"{fp.stem}_{i}"] = atoms
    return out


def render_markdown_report(report: AuditReport) -> str:
    counts = report.summary_counts()
    lines = [
        f"# mlip-fuzz Audit Report ({report.timestamp})",
        "",
        f"- **Models:** {', '.join(report.models)}",
        f"- **Oracles:** {', '.join(report.oracles)}",
        f"- **Seed:** `{report.seed}`",
        f"- **Summary:** PASS={counts['PASS']} | WARN={counts['WARN']} | FAIL={counts['FAIL']} | ERROR={counts['ERROR']}",
        "",
    ]

    failures = [f for f in report.findings if f.status in {"FAIL", "ERROR"}]
    if failures:
        lines.append("## Failures & Errors")
        lines.append("")
        lines.append("| Oracle | Model | Structure | Check | Status | Metric | Threshold | Details |")
        lines.append("|---|---|---|---|---|---:|---:|---|")
        for f in failures:
            val = f"{f.metric_value:.5g} {f.units}" if f.metric_value is not None else "—"
            thr = f"{f.threshold:.5g} {f.units}" if f.threshold is not None else "—"
            det = json.dumps(f.details)
            lines.append(
                f"| {f.oracle} | {f.model} | {f.structure} | {f.check} | **{f.status}** | {val} | {thr} | `{det}` |"
            )
        lines.append("")
    else:
        lines.append("## Failures & Errors\n\nNone — all checks passed or warned.\n")

    lines.append("## All Findings by Model & Oracle")
    lines.append("")
    lines.append("| Model | Oracle | PASS | WARN | FAIL | ERROR |")
    lines.append("|---|---|---:|---:|---:|---:|")
    pairs = sorted({(f.model, f.oracle) for f in report.findings})
    for m, o in pairs:
        sub = [f for f in report.findings if f.model == m and f.oracle == o]
        c = {k: sum(1 for x in sub if x.status == k) for k in ("PASS", "WARN", "FAIL", "ERROR")}
        lines.append(f"| {m} | {o} | {c['PASS']} | {c['WARN']} | {c['FAIL']} | {c['ERROR']} |")
    lines.append("")
    return "\n".join(lines)


def run_audit(
    model_names: list[str] | None = None,
    oracles: list[str] | None = None,
    subset: str = "fast",
    device: str = "cpu",
    seed: int = 42,
    structures_path: Path | None = None,
    output_dir: Path | None = None,
    calculators: dict[str, Calculator] | None = None,
    custom_specs: list[str] | None = None,
) -> AuditReport:
    """Execute the selected fuzzing oracles across registered and/or custom calculators."""
    selected = oracles or ALL_ORACLES
    rng = np.random.default_rng(seed)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    report_dir = (output_dir / f"audit_{ts}") if output_dir else None
    repro_dir = (report_dir / "reproducers") if report_dir else None

    if structures_path is not None:
        pristine = _load_custom_structures(structures_path)
    else:
        pristine = get_seed_crystals(subset=subset)

    rattled = get_rattled_variants(pristine, rng=rng)
    pairs = get_dimer_pairs(subset=subset)

    calcs: dict[str, Calculator] = {}
    for m in (model_names or []):
        calcs[m] = load_calculator(m, device=device)
    for spec in (custom_specs or []):
        c_name, c_obj = load_custom_calculator(spec, device=device)
        calcs[c_name] = c_obj
    if calculators:
        calcs.update(calculators)

    if not calcs:
        raise ValueError("Provide at least one model via model_names, custom_specs, or calculators.")

    all_names = list(calcs.keys())
    report = AuditReport(
        timestamp=ts,
        seed=seed,
        models=all_names,
        oracles=selected,
        metadata={"subset": subset, "device": device, "n_structures": len(pristine)},
    )

    for m_name, calc in calcs.items():
        if "representation" in selected:
            report.findings.extend(
                run_representation_oracle(m_name, calc, rattled, rng=rng, reproducer_dir=repro_dir)
            )
        if "conservation" in selected:
            report.findings.extend(
                run_conservation_oracle(m_name, calc, rattled, reproducer_dir=repro_dir)
            )
        if "dissociation" in selected:
            report.findings.extend(
                run_dissociation_oracle(m_name, calc, pairs, reproducer_dir=repro_dir)
            )
        if "symmetry" in selected:
            report.findings.extend(
                run_symmetry_oracle(m_name, calc, pristine, reproducer_dir=repro_dir)
            )
        if "locality" in selected:
            report.findings.extend(
                run_locality_oracle(m_name, calc, reproducer_dir=repro_dir, subset=subset)
            )

    if "differential" in selected and len(calcs) >= 2:
        report.findings.extend(
            run_differential_oracle(calcs, rattled, reproducer_dir=repro_dir)
        )

    if report_dir is not None:
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.json").write_text(json.dumps(report.to_dict(), indent=2))
        (report_dir / "report.md").write_text(render_markdown_report(report))

    return report


def audit_calculator(
    calc: Calculator,
    name: str = "custom",
    oracles: list[str] | None = None,
    subset: str = "fast",
    seed: int = 42,
    structures_path: Path | None = None,
    output_dir: Path | None = None,
) -> AuditReport:
    """Audit any custom ASE Calculator directly from Python."""
    selected = oracles or ["representation", "conservation", "dissociation", "symmetry", "locality"]
    return run_audit(
        calculators={name: calc},
        oracles=selected,
        subset=subset,
        seed=seed,
        structures_path=structures_path,
        output_dir=output_dir,
    )


def assert_physical_invariants(
    calc: Calculator,
    name: str = "custom",
    oracles: list[str] | None = None,
    subset: str = "fast",
    seed: int = 42,
    allow_warn: bool = True,
) -> AuditReport:
    """Pytest-friendly assertion helper: raises AssertionError if any physical invariant fails."""
    report = audit_calculator(calc, name=name, oracles=oracles, subset=subset, seed=seed)
    bad_statuses = {"FAIL", "ERROR"} if allow_warn else {"FAIL", "ERROR", "WARN"}
    bad = [f for f in report.findings if f.status in bad_statuses]
    if bad:
        lines = [f"Physical invariant check failed for '{name}' ({len(bad)} violations):"]
        for f in bad[:15]:
            val = f"{f.metric_value:.5g} {f.units}" if f.metric_value is not None else "error"
            lines.append(
                f"  - [{f.status}] {f.oracle}.{f.check} on {f.structure}: {f.metric_name}={val} (threshold={f.threshold}) {f.details}"
            )
        if len(bad) > 15:
            lines.append(f"  ... and {len(bad) - 15} more.")
        raise AssertionError("\n".join(lines))
    return report
