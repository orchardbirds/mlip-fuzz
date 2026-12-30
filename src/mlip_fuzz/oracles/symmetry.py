"""Oracle 4: Wyckoff zero-force symmetry check & relaxation symmetry-erasure audit via spglib."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import spglib
from ase import Atoms
from ase.calculators.calculator import Calculator
from ase.filters import FrechetCellFilter
from ase.io import write as ase_write
from ase.optimize import LBFGS

from mlip_fuzz.types import Finding

if hasattr(spglib, "error") and hasattr(spglib.error, "OLD_ERROR_HANDLING"):
    spglib.error.OLD_ERROR_HANDLING = False
elif hasattr(spglib, "OLD_ERROR_HANDLING"):
    spglib.OLD_ERROR_HANDLING = False


def _get_spacegroup(atoms: Atoms, symprec: float = 1e-2) -> tuple[int, str]:
    cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers)
    try:
        ds = spglib.get_symmetry_dataset(cell, symprec=symprec)
    except Exception:
        return 1, "P1"
    if ds is None:
        return 1, "P1"
    return int(ds.number), str(ds.international)


def _has_zero_force_symmetry(atoms: Atoms, symprec: float = 1e-3) -> bool:
    """Check if every atom sits on a site whose point-group symmetry forces net force to be zero."""
    cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers)
    try:
        sym = spglib.get_symmetry(cell, symprec=symprec)
    except Exception:
        return False
    if sym is None:
        return False
    rotations = sym["rotations"]
    translations = sym["translations"]
    scaled = atoms.get_scaled_positions()

    for i in range(len(atoms)):
        # Collect site-symmetry rotations that map atom i back to itself (mod 1)
        site_rots = []
        for R, t in zip(rotations, translations):
            mapped = (R @ scaled[i] + t) - scaled[i]
            mapped -= np.round(mapped)
            if np.linalg.norm(mapped) < 1e-3:
                site_rots.append(R)
        if not site_rots:
            return False
        # Average of site rotation matrices projects any vector onto invariant subspace
        proj = np.mean(site_rots, axis=0)
        if np.linalg.norm(proj) > 1e-6:
            return False
    return True


def run_symmetry_oracle(
    model_name: str,
    calc: Calculator,
    structures: dict[str, Atoms],
    reproducer_dir: Path | None = None,
    zero_force_fail: float = 1e-3,
    fmax: float = 0.01,
    max_steps: int = 80,
    vol_change_fail: float = 0.35,
) -> list[Finding]:
    """Audit symmetry-forced zero forces and space-group preservation under cell relaxation."""
    findings: list[Finding] = []

    for name, base_atoms in structures.items():
        # 1. Exact Wyckoff zero-force check (only when symmetry strictly requires F == 0)
        if _has_zero_force_symmetry(base_atoms):
            try:
                a0 = base_atoms.copy()
                a0.calc = calc
                f_max = float(np.max(np.abs(a0.get_forces())))
                status = (
                    "FAIL"
                    if f_max > zero_force_fail
                    else ("WARN" if f_max > zero_force_fail * 0.2 else "PASS")
                )
                findings.append(
                    Finding(
                        oracle="symmetry",
                        check="wyckoff_zero_force",
                        model=model_name,
                        structure=name,
                        status=status,
                        metric_name="max_abs_force",
                        metric_value=f_max,
                        threshold=zero_force_fail,
                        units="eV/A",
                    )
                )
            except Exception as exc:
                findings.append(
                    Finding(
                        oracle="symmetry",
                        check="wyckoff_zero_force",
                        model=model_name,
                        structure=name,
                        status="ERROR",
                        metric_name="exception",
                        metric_value=None,
                        threshold=None,
                        units="",
                        details={"error": repr(exc)},
                    )
                )

        # 2. Relaxation symmetry erasure & volume collapse check
        try:
            sg_before, sym_before = _get_spacegroup(base_atoms, symprec=1e-2)
            v_before = base_atoms.get_volume()

            a_rel = base_atoms.copy()
            a_rel.calc = calc
            has_stress = "stress" in getattr(calc, "implemented_properties", ["stress"])
            target_obj = FrechetCellFilter(a_rel) if has_stress else a_rel
            opt = LBFGS(target_obj, logfile=None)
            opt.run(fmax=fmax, steps=max_steps)

            sg_after, sym_after = _get_spacegroup(a_rel, symprec=1e-2)
            v_after = a_rel.get_volume()
            dv_rel = abs(v_after - v_before) / max(v_before, 1e-6)

            erased = sg_after < sg_before
            vol_bad = dv_rel > vol_change_fail
            status = "FAIL" if (erased or vol_bad) else "PASS"

            repro_path = None
            if status == "FAIL" and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"sym_erasure_{model_name}_{name}.extxyz"
                ase_write(str(p), [base_atoms, a_rel], format="extxyz")
                repro_path = str(p)

            findings.append(
                Finding(
                    oracle="symmetry",
                    check="relaxation_symmetry_preservation",
                    model=model_name,
                    structure=name,
                    status=status,
                    metric_name="rel_volume_change",
                    metric_value=dv_rel,
                    threshold=vol_change_fail,
                    units="frac",
                    details={
                        "sg_before": f"{sg_before} ({sym_before})",
                        "sg_after": f"{sg_after} ({sym_after})",
                        "symmetry_erased": erased,
                        "converged": bool(opt.converged()),
                        "n_steps": int(opt.nsteps),
                    },
                    reproducer_file=repro_path,
                )
            )
        except Exception as exc:
            findings.append(
                Finding(
                    oracle="symmetry",
                    check="relaxation_symmetry_preservation",
                    model=model_name,
                    structure=name,
                    status="ERROR",
                    metric_name="exception",
                    metric_value=None,
                    threshold=None,
                    units="",
                    details={"error": repr(exc)},
                )
            )

    return findings
