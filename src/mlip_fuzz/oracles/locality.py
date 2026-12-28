"""Oracle 6: Nearsightedness / Locality & 1/N Pair-Repulsion Dilution Fuzzer.

Tests whether a potential violates Kohn's nearsightedness of electronic matter:
1. spectator_force_coupling: Do disconnected spectator atoms 60 A away (zero edges,
   outside ZBL) alter forces on a target molecule?
2. remote_perturbation_coupling: Does deforming a disconnected cluster 60 A away
   change forces on the target molecule (non-zero cross-Hessian across empty vacuum)?
3. short_range_repulsion_dilution: Does adding disconnected spectator atoms dilute
   short-range pair repulsion (catches 1/N mean-aggregated ZBL bugs)?
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
from ase import Atoms
from ase.build import bulk
from ase.calculators.calculator import Calculator
from ase.io import write as ase_write

from mlip_fuzz.types import Finding


def _combine(a: Atoms, b: Atoms, box: float = 200.0) -> Atoms:
    return Atoms(
        symbols=list(a.symbols) + list(b.symbols),
        positions=np.vstack([a.positions, b.positions]),
        cell=[box, box, box],
        pbc=False,
    )


def _eval_forces(atoms: Atoms, calc: Calculator) -> np.ndarray:
    a = atoms.copy()
    a.calc = calc
    return np.asarray(a.get_forces(), dtype=np.float64)


def run_locality_oracle(
    model_name: str,
    calc: Calculator,
    reproducer_dir: Path | None = None,
    subset: str = "fast",
    force_coupling_fail: float = 1e-3,
    remote_perturb_fail: float = 1e-4,
    repulsion_dilution_fail_frac: float = 0.05,
) -> list[Finding]:
    """Audit zero-edge spectator force coupling, remote Hessian leakage, and 1/N ZBL dilution."""
    findings: list[Finding] = []

    if subset == "emt":
        target = Atoms(["Cu", "Au"], positions=[[0.0, 0.0, 0.0], [2.90, 0.0, 0.0]], cell=[200, 200, 200], pbc=False)
        close_pair = Atoms(["Cu", "Cu"], positions=[[0.0, 0.0, 0.0], [1.60, 0.0, 0.0]], cell=[200, 200, 200], pbc=False)
        spectator_elem = "Al"
        pair_label = "Cu-Au_2.90A"
        close_label = "Cu-Cu_1.60A"
    else:
        # Si-O at 2.00 A is > r_cov(Si)+r_cov(O)=1.77 A, so ZBL pair repulsion is identically 0
        target = Atoms(["Si", "O"], positions=[[0.0, 0.0, 0.0], [2.00, 0.0, 0.0]], cell=[200, 200, 200], pbc=False)
        close_pair = Atoms(["Si", "O"], positions=[[0.0, 0.0, 0.0], [0.70, 0.0, 0.0]], cell=[200, 200, 200], pbc=False)
        spectator_elem = "Cu"
        pair_label = "Si-O_2.00A"
        close_label = "Si-O_0.70A"

    spec_cluster = bulk(spectator_elem, "fcc", a=3.615 if spectator_elem == "Cu" else 4.05, cubic=True).repeat((2, 2, 2))
    spec_cluster.pbc = False
    spec_cluster.positions += np.array([60.0, 60.0, 60.0])

    spec_compressed = spec_cluster.copy()
    center = np.array([60.0, 60.0, 60.0])
    spec_compressed.positions = center + 0.90 * (spec_compressed.positions - center)

    # 1 & 2. Spectator force coupling + remote perturbation coupling across 60 A of empty vacuum
    try:
        f_alone = _eval_forces(target, calc)[:2]
        comb_1 = _combine(target, spec_cluster)
        f_with_spec = _eval_forces(comb_1, calc)[:2]
        comb_2 = _combine(target, spec_compressed)
        f_with_comp = _eval_forces(comb_2, calc)[:2]

        df_spec = float(np.max(np.abs(f_with_spec - f_alone)))
        rel_spec = df_spec / max(float(np.max(np.abs(f_alone))), 1e-12)
        status_spec = (
            "FAIL"
            if df_spec > force_coupling_fail
            else ("WARN" if df_spec > force_coupling_fail * 0.2 else "PASS")
        )
        repro_path = None
        if status_spec == "FAIL" and reproducer_dir is not None:
            reproducer_dir.mkdir(parents=True, exist_ok=True)
            p = reproducer_dir / f"loc_spectator_{model_name}_{pair_label}.extxyz"
            ase_write(str(p), [target, comb_1], format="extxyz")
            repro_path = str(p)

        findings.append(
            Finding(
                oracle="locality",
                check="spectator_force_coupling",
                model=model_name,
                structure=f"{pair_label}+{spectator_elem}32@60A",
                status=status_spec,
                metric_name="max_dF_vacuum_60A",
                metric_value=df_spec,
                threshold=force_coupling_fail,
                units="eV/A",
                details={
                    "F0_x_alone": round(float(f_alone[0, 0]), 6),
                    "F0_x_with_spectator": round(float(f_with_spec[0, 0]), 6),
                    "rel_change_pct": round(rel_spec * 100.0, 4),
                    "separation_A": 60.0,
                },
                reproducer_file=repro_path,
            )
        )

        df_remote = float(np.max(np.abs(f_with_comp - f_with_spec)))
        status_rem = (
            "FAIL"
            if df_remote > remote_perturb_fail
            else ("WARN" if df_remote > remote_perturb_fail * 0.2 else "PASS")
        )
        repro_rem = None
        if status_rem == "FAIL" and reproducer_dir is not None:
            reproducer_dir.mkdir(parents=True, exist_ok=True)
            p = reproducer_dir / f"loc_remote_hessian_{model_name}_{pair_label}.extxyz"
            ase_write(str(p), [comb_1, comb_2], format="extxyz")
            repro_rem = str(p)

        findings.append(
            Finding(
                oracle="locality",
                check="remote_perturbation_coupling",
                model=model_name,
                structure=f"{pair_label}+compressed_{spectator_elem}32@60A",
                status=status_rem,
                metric_name="max_dF_remote_strain_60A",
                metric_value=df_remote,
                threshold=remote_perturb_fail,
                units="eV/A",
                details={
                    "F0_x_uncompressed_spec": round(float(f_with_spec[0, 0]), 6),
                    "F0_x_compressed_spec": round(float(f_with_comp[0, 0]), 6),
                    "separation_A": 60.0,
                },
                reproducer_file=repro_rem,
            )
        )
    except Exception as exc:
        findings.append(
            Finding(
                oracle="locality",
                check="spectator_force_coupling",
                model=model_name,
                structure=pair_label,
                status="ERROR",
                metric_name="exception",
                metric_value=None,
                threshold=None,
                units="",
                details={"error": repr(exc)},
            )
        )

    # 3. 1/N short-range repulsion dilution test (catches mean-aggregated ZBL!)
    try:
        n_spec = 48
        spec_sym = "Al" if subset == "emt" else "He"
        spec_pos = [
            [40.0 + (k % 4) * 10.0, 40.0 + ((k // 4) % 4) * 10.0, 40.0 + (k // 16) * 10.0]
            for k in range(n_spec)
        ]
        isolated_specs = Atoms([spec_sym] * n_spec, positions=spec_pos, cell=[200, 200, 200], pbc=False)

        f_close_alone = _eval_forces(close_pair, calc)[:2]
        comb_close = _combine(close_pair, isolated_specs)
        f_close_diluted = _eval_forces(comb_close, calc)[:2]

        f_alone_mag = float(np.linalg.norm(f_close_alone[0]))
        df_close = float(np.linalg.norm(f_close_diluted[0] - f_close_alone[0]))
        frac_drop = df_close / max(f_alone_mag, 1e-12)

        status_dil = (
            "FAIL"
            if frac_drop > repulsion_dilution_fail_frac
            else ("WARN" if frac_drop > repulsion_dilution_fail_frac * 0.2 else "PASS")
        )
        repro_dil = None
        if status_dil == "FAIL" and reproducer_dir is not None:
            reproducer_dir.mkdir(parents=True, exist_ok=True)
            p = reproducer_dir / f"loc_zbl_dilution_{model_name}_{close_label}.extxyz"
            ase_write(str(p), [close_pair, comb_close], format="extxyz")
            repro_dil = str(p)

        findings.append(
            Finding(
                oracle="locality",
                check="short_range_repulsion_dilution",
                model=model_name,
                structure=f"{close_label}+{n_spec}{spec_sym}@40A",
                status=status_dil,
                metric_name="rel_repulsion_change",
                metric_value=frac_drop,
                threshold=repulsion_dilution_fail_frac,
                units="frac",
                details={
                    "F0_x_alone_eV_per_A": round(float(f_close_alone[0, 0]), 4),
                    "F0_x_with_48_spectators_eV_per_A": round(float(f_close_diluted[0, 0]), 4),
                    "rel_change_pct": round(frac_drop * 100.0, 2),
                },
                reproducer_file=repro_dil,
            )
        )
    except Exception as exc:
        findings.append(
            Finding(
                oracle="locality",
                check="short_range_repulsion_dilution",
                model=model_name,
                structure=close_label,
                status="ERROR",
                metric_name="exception",
                metric_value=None,
                threshold=None,
                units="",
                details={"error": repr(exc)},
            )
        )

    return findings
