"""Oracle 2: Conservation laws, gradient consistency (F = -dE/dr, stress = dE/dε), and closed-loop work."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from ase import Atoms
from ase.calculators.calculator import Calculator, PropertyNotImplementedError
from ase.io import write as ase_write

from mlip_fuzz.types import Finding

EV_A3_TO_GPA = 160.21766208


def _energy(atoms: Atoms, calc: Calculator) -> float:
    a = atoms.copy()
    a.calc = calc
    return float(a.get_potential_energy())


def _forces(atoms: Atoms, calc: Calculator) -> np.ndarray:
    a = atoms.copy()
    a.calc = calc
    return np.asarray(a.get_forces(), dtype=np.float64)


def run_conservation_oracle(
    model_name: str,
    calc: Calculator,
    structures: dict[str, Atoms],
    reproducer_dir: Path | None = None,
    fd_step_a: float = 2e-3,
    strain_step: float = 1e-3,
    n_atoms_fd: int = 2,
    force_fd_fail: float = 2e-2,
    stress_fd_fail_gpa: float = 0.5,
    newton_fail: float = 1e-3,
    loop_work_fail_ev: float = 2e-3,
) -> list[Finding]:
    """Audit Newton's 3rd law, analytical vs FD forces/stress, and closed-loop path work."""
    findings: list[Finding] = []

    for name, base_atoms in structures.items():
        # 1. Newton's 3rd Law (sum of forces == 0)
        try:
            f0 = _forces(base_atoms, calc)
            net_f = float(np.linalg.norm(f0.sum(axis=0)))
            status = "FAIL" if net_f > newton_fail else ("WARN" if net_f > newton_fail * 0.2 else "PASS")
            repro_path = None
            if status == "FAIL" and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"cons_newton_{model_name}_{name}.extxyz"
                ase_write(str(p), base_atoms, format="extxyz")
                repro_path = str(p)
            findings.append(
                Finding(
                    oracle="conservation",
                    check="newton_third_law",
                    model=model_name,
                    structure=name,
                    status=status,
                    metric_name="net_force_norm",
                    metric_value=net_f,
                    threshold=newton_fail,
                    units="eV/A",
                    details={"sum_F": [round(x, 6) for x in f0.sum(axis=0).tolist()]},
                    reproducer_file=repro_path,
                )
            )
        except Exception as exc:
            findings.append(
                Finding(
                    oracle="conservation",
                    check="newton_third_law",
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

        # 2. Finite-difference force consistency: F_i,a vs -(E(+h) - E(-h)) / (2h)
        try:
            atom_indices = list(range(min(n_atoms_fd, len(base_atoms))))
            max_err = 0.0
            worst_entry: dict = {}
            for idx in atom_indices:
                for axis in range(3):
                    a_plus = base_atoms.copy()
                    a_plus.positions[idx, axis] += fd_step_a
                    e_plus = _energy(a_plus, calc)

                    a_minus = base_atoms.copy()
                    a_minus.positions[idx, axis] -= fd_step_a
                    e_minus = _energy(a_minus, calc)

                    f_fd = -(e_plus - e_minus) / (2.0 * fd_step_a)
                    err = abs(float(f0[idx, axis]) - f_fd)
                    if err > max_err:
                        max_err = err
                        worst_entry = {
                            "atom_idx": idx,
                            "axis": axis,
                            "F_model": round(float(f0[idx, axis]), 6),
                            "F_fd": round(float(f_fd), 6),
                            "h_A": fd_step_a,
                        }

            status = "FAIL" if max_err > force_fd_fail else ("WARN" if max_err > force_fd_fail * 0.2 else "PASS")
            repro_path = None
            if status == "FAIL" and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"cons_fdforce_{model_name}_{name}.extxyz"
                ase_write(str(p), base_atoms, format="extxyz")
                repro_path = str(p)
            findings.append(
                Finding(
                    oracle="conservation",
                    check="fd_force_consistency",
                    model=model_name,
                    structure=name,
                    status=status,
                    metric_name="max_F_vs_FD_err",
                    metric_value=max_err,
                    threshold=force_fd_fail,
                    units="eV/A",
                    details=worst_entry,
                    reproducer_file=repro_path,
                )
            )
        except Exception as exc:
            findings.append(
                Finding(
                    oracle="conservation",
                    check="fd_force_consistency",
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

        # 3. Finite-difference stress consistency (for periodic cells)
        if any(base_atoms.pbc):
            try:
                a0 = base_atoms.copy()
                a0.calc = calc
                s_model = np.asarray(a0.get_stress(voigt=True), dtype=np.float64)
                vol = base_atoms.get_volume()

                # Voigt strain basis matrices S_k such that dE/dh = V * sigma_voigt[k]
                basis = [
                    np.array([[1, 0, 0], [0, 0, 0], [0, 0, 0]], dtype=np.float64),
                    np.array([[0, 0, 0], [0, 1, 0], [0, 0, 0]], dtype=np.float64),
                    np.array([[0, 0, 0], [0, 0, 0], [0, 0, 1]], dtype=np.float64),
                    np.array([[0, 0, 0], [0, 0, 0.5], [0, 0.5, 0]], dtype=np.float64),
                    np.array([[0, 0, 0.5], [0, 0, 0], [0.5, 0, 0]], dtype=np.float64),
                    np.array([[0, 0.5, 0], [0.5, 0, 0], [0, 0, 0]], dtype=np.float64),
                ]
                s_fd = np.zeros(6, dtype=np.float64)
                for k, mat in enumerate(basis):
                    a_p = base_atoms.copy()
                    a_p.set_cell(base_atoms.cell.array @ (np.eye(3) + strain_step * mat), scale_atoms=True)
                    e_p = _energy(a_p, calc)

                    a_m = base_atoms.copy()
                    a_m.set_cell(base_atoms.cell.array @ (np.eye(3) - strain_step * mat), scale_atoms=True)
                    e_m = _energy(a_m, calc)

                    s_fd[k] = (e_p - e_m) / (2.0 * strain_step * vol)

                err_gpa = float(np.max(np.abs(s_model - s_fd)) * EV_A3_TO_GPA)
                status = (
                    "FAIL"
                    if err_gpa > stress_fd_fail_gpa
                    else ("WARN" if err_gpa > stress_fd_fail_gpa * 0.2 else "PASS")
                )
                repro_path = None
                if status == "FAIL" and reproducer_dir is not None:
                    reproducer_dir.mkdir(parents=True, exist_ok=True)
                    p = reproducer_dir / f"cons_fdstress_{model_name}_{name}.extxyz"
                    ase_write(str(p), base_atoms, format="extxyz")
                    repro_path = str(p)
                findings.append(
                    Finding(
                        oracle="conservation",
                        check="fd_stress_consistency",
                        model=model_name,
                        structure=name,
                        status=status,
                        metric_name="max_stress_vs_FD_err",
                        metric_value=err_gpa,
                        threshold=stress_fd_fail_gpa,
                        units="GPa",
                        details={
                            "stress_model_GPa": [round(x * EV_A3_TO_GPA, 4) for x in s_model.tolist()],
                            "stress_fd_GPa": [round(x * EV_A3_TO_GPA, 4) for x in s_fd.tolist()],
                        },
                        reproducer_file=repro_path,
                    )
                )
            except (PropertyNotImplementedError, NotImplementedError):
                pass
            except Exception as exc:
                findings.append(
                    Finding(
                        oracle="conservation",
                        check="fd_stress_consistency",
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

        # 4. Closed-loop work integral ∮ F · dr around a square loop in xy-plane (non-conservative detector)
        try:
            delta = 0.08  # Angstrom loop side
            n_seg = 4
            # 4 edges of square: +x, +y, -x, -y
            corners = [
                np.array([0.0, 0.0, 0.0]),
                np.array([delta, 0.0, 0.0]),
                np.array([delta, delta, 0.0]),
                np.array([0.0, delta, 0.0]),
                np.array([0.0, 0.0, 0.0]),
            ]
            work = 0.0
            for c_start, c_end in zip(corners[:-1], corners[1:]):
                dr = (c_end - c_start) / n_seg
                for s in range(n_seg):
                    mid = c_start + (s + 0.5) * dr
                    a_mid = base_atoms.copy()
                    a_mid.positions[0] += mid
                    f_mid = _forces(a_mid, calc)[0]
                    work += float(np.dot(f_mid, dr))

            abs_work = abs(work)
            status = (
                "FAIL"
                if abs_work > loop_work_fail_ev
                else ("WARN" if abs_work > loop_work_fail_ev * 0.2 else "PASS")
            )
            repro_path = None
            if status == "FAIL" and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"cons_loopwork_{model_name}_{name}.extxyz"
                ase_write(str(p), base_atoms, format="extxyz")
                repro_path = str(p)
            findings.append(
                Finding(
                    oracle="conservation",
                    check="closed_loop_work",
                    model=model_name,
                    structure=name,
                    status=status,
                    metric_name="abs_loop_work",
                    metric_value=abs_work,
                    threshold=loop_work_fail_ev,
                    units="eV",
                    details={"signed_work_eV": round(work, 7), "loop_side_A": delta},
                    reproducer_file=repro_path,
                )
            )
        except Exception as exc:
            findings.append(
                Finding(
                    oracle="conservation",
                    check="closed_loop_work",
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
