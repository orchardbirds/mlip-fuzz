"""Oracle 3: Size consistency, dissociation paradoxes (MLIP Detective generalization), and short-range repulsion."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from ase import Atoms
from ase.calculators.calculator import Calculator
from ase.data import atomic_numbers, covalent_radii
from ase.io import write as ase_write

from mlip_fuzz.types import Finding


def _make_box_atoms(symbols: list[str], positions: list[list[float]], box: float = 35.0, pbc: bool = False) -> Atoms:
    return Atoms(symbols=symbols, positions=positions, cell=[box, box, box], pbc=pbc)


def _eval_energy(atoms: Atoms, calc: Calculator) -> float:
    a = atoms.copy()
    a.calc = calc
    return float(a.get_potential_energy())


def run_dissociation_oracle(
    model_name: str,
    calc: Calculator,
    pairs: list[tuple[str, str]],
    reproducer_dir: Path | None = None,
    far_dist: float = 16.0,
    size_consistency_fail_ev: float = 1e-2,
) -> list[Finding]:
    """Audit far-field additivity, short-range repulsive wall collapse, and bound-above-dissociation paradoxes."""
    findings: list[Finding] = []
    # Cache isolated single-atom energies
    atom_e_cache: dict[str, float] = {}

    def get_single_energy(sym: str) -> float:
        if sym not in atom_e_cache:
            a = _make_box_atoms([sym], [[17.5, 17.5, 17.5]], box=35.0, pbc=False)
            try:
                atom_e_cache[sym] = _eval_energy(a, calc)
            except Exception:
                # Some periodic-only calculators need pbc=True
                a.pbc = True
                atom_e_cache[sym] = _eval_energy(a, calc)
        return atom_e_cache[sym]

    for sym_a, sym_b in pairs:
        pair_name = f"{sym_a}-{sym_b}"
        try:
            ea = get_single_energy(sym_a)
            eb = get_single_energy(sym_b)
            e_sep_sum = ea + eb

            # 1. Size-consistency / far-field additivity: E(A + B at 16 Å) == E(A) + E(B)
            dimer_far = _make_box_atoms(
                [sym_a, sym_b],
                [[10.0, 17.5, 17.5], [10.0 + far_dist, 17.5, 17.5]],
                box=40.0,
                pbc=False,
            )
            try:
                e_far = _eval_energy(dimer_far, calc)
            except Exception:
                dimer_far.pbc = True
                e_far = _eval_energy(dimer_far, calc)

            size_err = abs(e_far - e_sep_sum)
            status_sc = (
                "FAIL"
                if size_err > size_consistency_fail_ev
                else ("WARN" if size_err > size_consistency_fail_ev * 0.2 else "PASS")
            )
            findings.append(
                Finding(
                    oracle="dissociation",
                    check="size_consistency_far_field",
                    model=model_name,
                    structure=pair_name,
                    status=status_sc,
                    metric_name="abs_additivity_err",
                    metric_value=size_err,
                    threshold=size_consistency_fail_ev,
                    units="eV",
                    details={
                        "E_far": round(e_far, 6),
                        "E_A_plus_E_B": round(e_sep_sum, 6),
                        "far_dist_A": far_dist,
                    },
                )
            )

            # 2. Dimer curve scan from 0.55 Å to 6.5 Å
            r_cov = covalent_radii[atomic_numbers[sym_a]] + covalent_radii[atomic_numbers[sym_b]]
            r_grid = np.concatenate([
                np.linspace(0.55, 1.4, 10),
                np.linspace(1.5, 3.5, 15),
                np.linspace(3.75, 6.5, 12),
            ])
            energies = []
            for r in r_grid:
                d = _make_box_atoms(
                    [sym_a, sym_b],
                    [[10.0, 17.5, 17.5], [10.0 + float(r), 17.5, 17.5]],
                    box=40.0,
                    pbc=dimer_far.pbc,
                )
                energies.append(_eval_energy(d, calc))
            energies_arr = np.asarray(energies, dtype=np.float64)
            e_bind = energies_arr - e_far

            # Check A: Short-range repulsive wall "black hole" (energy dropping as r -> 0 below 0.75 * r_cov)
            short_mask = r_grid < min(0.95, 0.75 * r_cov)
            short_idx = np.where(short_mask)[0]
            black_hole = False
            min_short_slope = 0.0
            if len(short_idx) >= 2:
                # As r decreases, energy must increase -> dE/dr < 0
                dE_dr = np.diff(e_bind[short_idx]) / np.diff(r_grid[short_idx])
                max_pos_slope = float(np.max(dE_dr))
                min_short_slope = max_pos_slope
                if max_pos_slope > 0.5:  # energy turns downward toward r -> 0!
                    black_hole = True

            # Also check if shortest point is lower than minimum in physical bonding window
            phys_mask = (r_grid >= max(0.7, 0.6 * r_cov)) & (r_grid <= 4.5)
            phys_min_idx = int(np.where(phys_mask)[0][np.argmin(e_bind[phys_mask])])
            phys_min_e = float(e_bind[phys_min_idx])
            phys_min_r = float(r_grid[phys_min_idx])
            if float(e_bind[0]) < phys_min_e - 0.05:
                black_hole = True

            repro_path = None
            if black_hole and reproducer_dir is not None:
                reproducer_dir.mkdir(parents=True, exist_ok=True)
                p = reproducer_dir / f"dissoc_blackhole_{model_name}_{pair_name}.extxyz"
                d_bad = _make_box_atoms(
                    [sym_a, sym_b],
                    [[10.0, 17.5, 17.5], [10.0 + float(r_grid[0]), 17.5, 17.5]],
                    box=40.0,
                    pbc=dimer_far.pbc,
                )
                ase_write(str(p), d_bad, format="extxyz")
                repro_path = str(p)

            findings.append(
                Finding(
                    oracle="dissociation",
                    check="short_range_repulsion",
                    model=model_name,
                    structure=pair_name,
                    status="FAIL" if black_hole else "PASS",
                    metric_name="max_short_range_dE_dr",
                    metric_value=min_short_slope,
                    threshold=0.5,
                    units="eV/A",
                    details={
                        "r_cov_sum_A": round(float(r_cov), 3),
                        "E_bind_at_0.55A_eV": round(float(e_bind[0]), 4),
                        "phys_min_r_A": round(phys_min_r, 3),
                        "phys_min_E_bind_eV": round(phys_min_e, 4),
                    },
                    reproducer_file=repro_path,
                )
            )

            # Check B: Spurious positive-energy local minimum (bound pocket higher than separated atoms)
            # Find interior local minima in [0.9, 5.0] Å
            spurious_min_e = 0.0
            spurious_r = None
            for i in range(1, len(r_grid) - 1):
                if 0.9 <= r_grid[i] <= 5.0:
                    if e_bind[i] < e_bind[i - 1] - 1e-3 and e_bind[i] < e_bind[i + 1] - 1e-3:
                        if e_bind[i] > 0.05 and e_bind[i] > spurious_min_e:
                            spurious_min_e = float(e_bind[i])
                            spurious_r = float(r_grid[i])

            findings.append(
                Finding(
                    oracle="dissociation",
                    check="bound_above_dissociation",
                    model=model_name,
                    structure=pair_name,
                    status="FAIL" if spurious_r is not None else "PASS",
                    metric_name="spurious_local_min_E_bind",
                    metric_value=spurious_min_e,
                    threshold=0.05,
                    units="eV",
                    details={
                        "spurious_min_r_A": round(spurious_r, 3) if spurious_r is not None else None,
                        "global_phys_min_r_A": round(phys_min_r, 3),
                        "global_phys_min_E_bind_eV": round(phys_min_e, 4),
                    },
                )
            )

        except Exception as exc:
            findings.append(
                Finding(
                    oracle="dissociation",
                    check="dimer_scan",
                    model=model_name,
                    structure=pair_name,
                    status="ERROR",
                    metric_name="exception",
                    metric_value=None,
                    threshold=None,
                    units="",
                    details={"error": repr(exc)},
                )
            )

    return findings
