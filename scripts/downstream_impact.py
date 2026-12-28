"""Quantify downstream workflow impact of non-locality & 1/N ZBL dilution in uMLIPs.

Workflow A (Catalysis): CO adsorption on Cu(111) slab.
  Compares two textbook definitions of adsorption energy:
    E_ads_sep   = E(slab + CO_bound) - E(slab) - E(CO_gas)
    E_ads_far   = E(slab + CO_bound) - E(slab + CO @ 15 A in vacuum)
  Their difference Delta_ref = E(slab + CO @ 15 A) - (E(slab) + E(CO_gas)) MUST be 0
  for any size-consistent short-range potential, and the force on CO at 15 A in vacuum
  above the slab MUST equal the force on isolated gas-phase CO.

Workflow B (Point Defects): Neutral monovacancy in diamond Si (unrelaxed).
  For a short-range potential with r_cut <= 6 A, once periodic supercell length L > 2 * r_cut
  (3x3x3: L = 16.29 A, 4x4x4: L = 21.72 A), the unrelaxed vacancy formation energy
    E_vac(N) = E(N-1) - ((N-1)/N) * E(N)
  and the forces on the 4 nearest neighbors of the vacancy MUST be strictly invariant
  between 3x3x3 and 4x4x4 (0.000 meV and 0.000 eV/A drift).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np
from ase import Atoms
from ase.build import add_adsorbate, bulk, fcc111

from mlip_fuzz.calculators import load_calculator


def _eval_ef(atoms: Atoms, calc) -> tuple[float, np.ndarray]:
    a = atoms.copy()
    a.info.clear()  # Avoid mace-torch check_state crash on numpy arrays in fcc111 adsorbate_info
    a.calc = calc
    return float(a.get_potential_energy()), np.asarray(a.get_forces(), dtype=np.float64)


def run_catalysis_workflow(calc, slab_sizes: list[tuple[int, int, int]]) -> list[dict]:
    """Measure CO/Cu(111) adsorption reference discrepancy and vacuum-CO force shift."""
    # Slightly stretched CO (1.20 A vs ~1.13 A eq) so intramolecular force is non-trivial (~5-8 eV/A)
    co_gas = Atoms("CO", positions=[[0.0, 0.0, 0.0], [0.0, 0.0, 1.20]], cell=[30.0, 30.0, 30.0], pbc=False)
    e_co, f_co = _eval_ef(co_gas, calc)
    f_co_z = float(f_co[0, 2])  # force on C along bond axis

    results = []
    for nx, ny, nz in slab_sizes:
        slab = fcc111("Cu", size=(nx, ny, nz), a=3.615, vacuum=15.0)
        # Ensure tall enough z-cell so CO at z_top + 15 A is >= 15 A from BOTH slab surfaces under PBC
        z_top = float(slab.positions[:, 2].max())
        z_bot = float(slab.positions[:, 2].min())
        slab_thick = z_top - z_bot
        z_cell = slab_thick + 36.0  # 18 A clearance on each side!
        slab.cell[2, 2] = z_cell
        slab.positions[:, 2] -= z_bot - 3.0  # place slab bottom at z = 3 A
        slab.pbc = [True, True, True]

        e_slab, _ = _eval_ef(slab, calc)

        # Bound CO on top site (height = 1.90 A above top Cu)
        bound = slab.copy()
        co_mol = Atoms("CO", positions=[[0.0, 0.0, 0.0], [0.0, 0.0, 1.20]])
        add_adsorbate(bound, co_mol, height=1.90, position="ontop")
        e_bound, _ = _eval_ef(bound, calc)

        # Separated CO floating 16 A above top Cu (and ~18.8 A below periodic bottom image!)
        far = slab.copy()
        add_adsorbate(far, co_mol, height=16.0, position="ontop")
        e_far, f_far = _eval_ef(far, calc)
        f_far_c_z = float(f_far[-2, 2])  # C is second-to-last atom

        e_ads_sep = e_bound - e_slab - e_co
        e_ads_far = e_bound - e_far
        delta_ref_mev = (e_far - (e_slab + e_co)) * 1000.0
        df_co_z = abs(f_far_c_z - f_co_z)

        results.append({
            "slab_size": f"{nx}x{ny}x{nz}",
            "n_cu": len(slab),
            "E_ads_separated_eV": round(e_ads_sep, 6),
            "E_ads_in_box_16A_eV": round(e_ads_far, 6),
            "ref_discrepancy_meV": round(delta_ref_mev, 4),
            "F_C_z_gas_eV_A": round(f_co_z, 6),
            "F_C_z_above_slab_16A_eV_A": round(f_far_c_z, 6),
            "vacuum_CO_force_err_meV_A": round(df_co_z * 1000.0, 4),
        })
    return results


def run_vacancy_workflow(calc, supercells: list[int]) -> list[dict]:
    """Measure unrelaxed neutral Si monovacancy E_vac and NN forces vs. supercell size."""
    si_conv = bulk("Si", "diamond", a=5.431, cubic=True)  # 8 atoms, a = 5.431 A
    results = []
    for n_rep in supercells:
        pristine = si_conv.repeat((n_rep, n_rep, n_rep))
        L = float(pristine.cell.lengths()[0])
        n_prist = len(pristine)
        e_prist, _ = _eval_ef(pristine, calc)

        # Remove atom 0 to create neutral monovacancy
        pos0 = pristine.positions[0].copy()
        vac = pristine.copy()
        del vac[0]
        e_vac_cell, f_vac = _eval_ef(vac, calc)

        e_form = e_vac_cell - ((n_prist - 1) / n_prist) * e_prist

        # Find the 4 nearest neighbors of the removed atom (distance ~ 2.35 A)
        vecs = vac.positions - pos0
        # Minimum image in cubic cell
        vecs -= L * np.round(vecs / L)
        dists = np.linalg.norm(vecs, axis=1)
        nn_idx = np.argsort(dists)[:4]
        nn_f_mag = float(np.mean(np.linalg.norm(f_vac[nn_idx], axis=1)))
        nn_f_max = float(np.max(np.linalg.norm(f_vac[nn_idx], axis=1)))

        results.append({
            "supercell": f"{n_rep}x{n_rep}x{n_rep}",
            "L_A": round(L, 3),
            "n_atoms_pristine": n_prist,
            "E_vac_unrelaxed_eV": round(e_form, 6),
            "nn_mean_force_eV_A": round(nn_f_mag, 6),
            "nn_max_force_eV_A": round(nn_f_max, 6),
        })
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Downstream catalysis & defect impact benchmark.")
    parser.add_argument("--models", required=True, help="Comma-separated model names.")
    parser.add_argument("--out", type=Path, required=True, help="Output JSON file path.")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()

    model_names = [m.strip() for m in args.models.split(",") if m.strip()]
    slab_sizes = [(2, 2, 3), (3, 3, 4), (4, 4, 5)]
    supercells = [2, 3, 4]

    output: dict[str, dict] = {}
    for m in model_names:
        print(f"=== Running downstream workflows for {m} ===", flush=True)
        kwargs = {"precision": "float64"} if m.startswith("orb") else (
            {"default_dtype": "float64"} if m.startswith("mace") else {}
        )
        calc = load_calculator(m, device=args.device, **kwargs)
        cat_res = run_catalysis_workflow(calc, slab_sizes)
        vac_res = run_vacancy_workflow(calc, supercells)
        output[m] = {"catalysis_co_cu111": cat_res, "si_vacancy": vac_res}
        print(f"  Done {m}: CO/Cu111 ref_discrepancy_meV={[r['ref_discrepancy_meV'] for r in cat_res]}", flush=True)
        print(f"  Done {m}: Si E_vac (2x2x2 -> 4x4x4)={[r['E_vac_unrelaxed_eV'] for r in vac_res]}", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2))
    print(f"Saved results to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
