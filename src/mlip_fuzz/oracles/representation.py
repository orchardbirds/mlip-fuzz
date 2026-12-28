"""Oracle 1: Representation invariance & SE(3)/O(3) equivariance metamorphic fuzzer."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from ase import Atoms
from ase.calculators.calculator import Calculator, PropertyNotImplementedError
from ase.io import write as ase_write
from ase.stress import voigt_6_to_full_3x3_stress
from scipy.spatial.transform import Rotation

from mlip_fuzz.types import Finding

EV_A3_TO_GPA = 160.21766208


def _eval(atoms: Atoms, calc: Calculator) -> tuple[float, np.ndarray, np.ndarray | None]:
    a = atoms.copy()
    a.calc = calc
    energy = float(a.get_potential_energy())
    forces = np.asarray(a.get_forces(), dtype=np.float64)
    stress = None
    if any(a.pbc):
        try:
            s_voigt = np.asarray(a.get_stress(voigt=True), dtype=np.float64)
            stress = voigt_6_to_full_3x3_stress(s_voigt)
        except (PropertyNotImplementedError, NotImplementedError, ValueError):
            stress = None
    return energy, forces, stress


def _make_unimodular_transform(atoms: Atoms, matrix: np.ndarray) -> Atoms:
    """Apply an exact unimodular lattice change L' = M @ L (|det(M)| = 1) with identical crystal."""
    a = atoms.copy()
    new_cell = matrix @ a.cell.array
    a.set_cell(new_cell, scale_atoms=False)
    a.wrap()
    return a


def _status(val: float, warn_tol: float, fail_tol: float) -> str:
    if val > fail_tol:
        return "FAIL"
    if val > warn_tol:
        return "WARN"
    return "PASS"


def run_representation_oracle(
    model_name: str,
    calc: Calculator,
    structures: dict[str, Atoms],
    rng: np.random.Generator,
    reproducer_dir: Path | None = None,
    energy_fail_mev: float = 1.0,
    force_fail_ev_a: float = 1e-2,
    stress_fail_gpa: float = 0.1,
) -> list[Finding]:
    """Run exact cell, PBC, permutation, SE(3), and O(3) invariance/equivariance checks."""
    findings: list[Finding] = []

    for name, base_atoms in structures.items():
        try:
            e0, f0, s0 = _eval(base_atoms, calc)
        except Exception as exc:
            findings.append(
                Finding(
                    oracle="representation",
                    check="baseline_eval",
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
            continue

        n0 = len(base_atoms)
        e0_pa = e0 / n0

        # Build metamorphic test variants: (check_name, transformed_atoms, expected_f, expected_s)
        variants: list[tuple[str, Atoms, np.ndarray, np.ndarray | None]] = []

        # 1. Mild unimodular shear (det = 1)
        m_mild = np.array([[1, 1, 0], [0, 1, 0], [0, 0, 1]], dtype=int)
        variants.append(("unimodular_shear_mild", _make_unimodular_transform(base_atoms, m_mild), f0, s0))

        # 2. Extreme unimodular shear (det = 1, acute skewed cell — kills naive MIC/neighbor lists)
        m_ext = np.array([[1, 2, 1], [0, 1, 1], [0, 0, 1]], dtype=int)
        variants.append(("unimodular_shear_extreme", _make_unimodular_transform(base_atoms, m_ext), f0, s0))

        # 3. Supercell 2x1x1 (intensive E/atom, force & stress replication)
        a_sup = base_atoms.repeat((2, 1, 1))
        f_sup_exp = np.vstack([f0, f0])
        variants.append(("supercell_2x1x1", a_sup, f_sup_exp, s0))

        # 4. Large unwrapped PBC lattice shift + fractional wrap shift
        a_shift = base_atoms.copy()
        cell = a_shift.cell.array
        a_shift.positions = a_shift.positions + 7.0 * cell[0] - 5.0 * cell[1] + 3.0 * cell[2]
        variants.append(("pbc_large_lattice_shift", a_shift, f0, s0))

        a_frac = base_atoms.copy()
        a_frac.positions = a_frac.positions + (0.37 * cell[0] + 0.61 * cell[1] + 0.19 * cell[2])
        a_frac.wrap()
        variants.append(("pbc_fractional_wrap", a_frac, f0, s0))

        # 5. Exact SE(3) rotation + translation
        rot = Rotation.random(random_state=int(rng.integers(0, 2**31 - 1))).as_matrix()
        trans = rng.uniform(-10.0, 10.0, size=3)
        a_se3 = base_atoms.copy()
        a_se3.set_cell(a_se3.cell.array @ rot.T, scale_atoms=False)
        a_se3.positions = a_se3.positions @ rot.T + trans
        f_se3_exp = f0 @ rot.T
        s_se3_exp = (rot @ s0 @ rot.T) if s0 is not None else None
        variants.append(("se3_rotation_translation", a_se3, f_se3_exp, s_se3_exp))

        # 6. Atom index permutation
        perm = rng.permutation(n0)
        a_perm = base_atoms[perm]
        variants.append(("atom_permutation", a_perm, f0[perm], s0))

        # 7. O(3) mirror reflection with right-handed cell preserved (swap rows 0 and 1 after z-flip)
        m_ref = np.diag([1.0, 1.0, -1.0])
        a_ref = base_atoms.copy()
        new_cell_ref = a_ref.cell.array @ m_ref.T
        new_cell_ref = new_cell_ref[[1, 0, 2], :]  # restores det > 0
        a_ref.set_cell(new_cell_ref, scale_atoms=False)
        a_ref.positions = a_ref.positions @ m_ref.T
        a_ref.wrap()
        f_ref_exp = f0 @ m_ref.T
        s_ref_exp = (m_ref @ s0 @ m_ref.T) if s0 is not None else None
        variants.append(("o3_mirror_reflection", a_ref, f_ref_exp, s_ref_exp))

        for check_name, var_atoms, f_exp, s_exp in variants:
            try:
                e1, f1, s1 = _eval(var_atoms, calc)
                de_mev = abs((e1 / len(var_atoms)) - e0_pa) * 1000.0
                df_max = float(np.max(np.abs(f1 - f_exp)))
                ds_gpa = (
                    float(np.max(np.abs(s1 - s_exp)) * EV_A3_TO_GPA)
                    if (s1 is not None and s_exp is not None)
                    else 0.0
                )

                statuses = [
                    _status(de_mev, energy_fail_mev * 0.2, energy_fail_mev),
                    _status(df_max, force_fail_ev_a * 0.2, force_fail_ev_a),
                    _status(ds_gpa, stress_fail_gpa * 0.2, stress_fail_gpa),
                ]
                overall = "FAIL" if "FAIL" in statuses else ("WARN" if "WARN" in statuses else "PASS")

                repro_path = None
                if overall == "FAIL" and reproducer_dir is not None:
                    reproducer_dir.mkdir(parents=True, exist_ok=True)
                    p = reproducer_dir / f"rep_{model_name}_{name}_{check_name}.extxyz"
                    ase_write(str(p), [base_atoms, var_atoms], format="extxyz")
                    repro_path = str(p)

                findings.append(
                    Finding(
                        oracle="representation",
                        check=check_name,
                        model=model_name,
                        structure=name,
                        status=overall,
                        metric_name="max_force_err",
                        metric_value=df_max,
                        threshold=force_fail_ev_a,
                        units="eV/A",
                        details={
                            "dE_meV_per_atom": round(de_mev, 6),
                            "max_dF_eV_per_A": round(df_max, 6),
                            "max_dStress_GPa": round(ds_gpa, 6),
                        },
                        reproducer_file=repro_path,
                    )
                )
            except Exception as exc:
                findings.append(
                    Finding(
                        oracle="representation",
                        check=check_name,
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
