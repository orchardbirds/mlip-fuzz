"""Oracle 5: Cross-model differential disagreement mining (zero-DFT failure discovery)."""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
import numpy as np
from ase import Atoms
from ase.calculators.calculator import Calculator, PropertyNotImplementedError
from ase.io import write as ase_write

from mlip_fuzz.types import Finding

EV_A3_TO_GPA = 160.21766208


def run_differential_oracle(
    models: dict[str, Calculator],
    structures: dict[str, Atoms],
    reproducer_dir: Path | None = None,
    force_disagree_fail: float = 0.25,
    stress_disagree_fail_gpa: float = 2.0,
) -> list[Finding]:
    """Compare >=2 models on the same structures and rank the worst physical disagreements."""
    if len(models) < 2:
        return []

    findings: list[Finding] = []
    model_names = list(models.keys())

    # Evaluate every structure with every model
    cache: dict[str, dict[str, tuple[float, np.ndarray, np.ndarray | None]]] = {}
    for s_name, atoms in structures.items():
        cache[s_name] = {}
        for m_name, calc in models.items():
            try:
                a = atoms.copy()
                a.calc = calc
                e = float(a.get_potential_energy()) / len(a)
                f = np.asarray(a.get_forces(), dtype=np.float64)
                s = None
                if any(a.pbc):
                    try:
                        s = np.asarray(a.get_stress(voigt=True), dtype=np.float64) * EV_A3_TO_GPA
                    except (PropertyNotImplementedError, NotImplementedError):
                        s = None
                cache[s_name][m_name] = (e, f, s)
            except Exception as exc:
                findings.append(
                    Finding(
                        oracle="differential",
                        check="model_eval",
                        model=m_name,
                        structure=s_name,
                        status="ERROR",
                        metric_name="exception",
                        metric_value=None,
                        threshold=None,
                        units="",
                        details={"error": repr(exc)},
                    )
                )

    for s_name, atoms in structures.items():
        for m1, m2 in combinations(model_names, 2):
            if m1 not in cache[s_name] or m2 not in cache[s_name]:
                continue
            _, f1, s1 = cache[s_name][m1]
            _, f2, s2 = cache[s_name][m2]

            df = f1 - f2
            f_rmse = float(np.sqrt(np.mean(df**2)))
            f_max = float(np.max(np.abs(df)))
            s_max = float(np.max(np.abs(s1 - s2))) if (s1 is not None and s2 is not None) else 0.0

            status = (
                "FAIL"
                if (f_max > force_disagree_fail or s_max > stress_disagree_fail_gpa)
                else (
                    "WARN"
                    if (f_max > force_disagree_fail * 0.4 or s_max > stress_disagree_fail_gpa * 0.4)
                    else "PASS"
                )
            )
            repro_path = None
            if status == "FAIL" and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"diff_{m1}_vs_{m2}_{s_name}.extxyz"
                a_out = atoms.copy()
                a_out.arrays[f"forces_{m1}"] = f1
                a_out.arrays[f"forces_{m2}"] = f2
                ase_write(str(p), a_out, format="extxyz")
                repro_path = str(p)

            findings.append(
                Finding(
                    oracle="differential",
                    check=f"disagreement_{m1}_vs_{m2}",
                    model=f"{m1} vs {m2}",
                    structure=s_name,
                    status=status,
                    metric_name="max_force_disagreement",
                    metric_value=f_max,
                    threshold=force_disagree_fail,
                    units="eV/A",
                    details={
                        "force_rmse_eV_per_A": round(f_rmse, 5),
                        "force_max_eV_per_A": round(f_max, 5),
                        "stress_max_GPa": round(s_max, 4),
                    },
                    reproducer_file=repro_path,
                )
            )

    return findings
