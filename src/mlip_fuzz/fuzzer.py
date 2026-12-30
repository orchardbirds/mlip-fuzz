"""Adaptive property-based fuzzer (`mlip-fuzz fuzz`) with bisection refinement & auto-reproducers.

Campaigns:
1. `pairs`:  Adaptive periodic-table sweep hunting short-range repulsive "black holes"
             and far-field size-consistency violations across diverse element pairs.
2. `cutoff`: Adaptive 3D ray + bisection hunter that zooms into radial cutoff kinks
             and fixed-k kNN neighbor-swapping discontinuities to < 1e-3 A precision.
3. `cells`:  Adversarial SL(3, Z) unimodular shear escalation testing progressively
             skewed periodic cells (exact det(M) = 1, angles down to 15 deg).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import numpy as np
from ase import Atoms
from ase.calculators.calculator import Calculator, PropertyNotImplementedError
from ase.data import atomic_numbers, covalent_radii
from ase.stress import voigt_6_to_full_3x3_stress

from mlip_fuzz.calculators import load_calculator, load_custom_calculator
from mlip_fuzz.reproducer import write_standalone_reproducer
from mlip_fuzz.seeds import get_rattled_variants, get_seed_crystals

EV_A3_TO_GPA = 160.21766208

ELEMENT_POOLS: dict[str, list[str]] = {
    "emt": ["Al", "Cu", "Ag", "Au", "Ni", "Pd", "Pt"],
    "common": [
        "H", "Li", "Be", "B", "C", "N", "O", "F", "Na", "Mg", "Al", "Si", "P", "S", "Cl",
        "K", "Ca", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As",
        "Se", "Br", "Zr", "Mo", "Ag", "Sn", "I", "Ba", "W", "Pt", "Au", "Pb",
    ],
    "periodic": [
        "H", "Li", "Be", "B", "C", "N", "O", "F", "Na", "Mg", "Al", "Si", "P", "S", "Cl",
        "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge",
        "As", "Se", "Br", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Ru", "Rh", "Pd", "Ag", "Cd",
        "In", "Sn", "Sb", "Te", "I", "Cs", "Ba", "La", "Ce", "Nd", "Gd", "Hf", "Ta", "W",
        "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi",
    ],
}

ALL_CAMPAIGNS = ["pairs", "cutoff", "cells"]


@dataclass
class FuzzHit:
    """A single discovered physical invariant violation from an adaptive fuzz campaign."""

    campaign: str
    check: str
    model: str
    structure: str
    severity: str  # "FAIL" | "WARN"
    metric_name: str
    metric_value: float
    threshold: float
    units: str
    details: dict[str, Any] = field(default_factory=dict)
    extxyz_file: str | None = None
    reproducer_py: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _eval_ef(atoms: Atoms, calc: Calculator) -> tuple[float, np.ndarray]:
    a = atoms.copy()
    a.info.clear()
    a.calc = calc
    return float(a.get_potential_energy()), np.asarray(a.get_forces(), dtype=np.float64)


def _eval_efs(atoms: Atoms, calc: Calculator) -> tuple[float, np.ndarray, np.ndarray | None]:
    a = atoms.copy()
    a.info.clear()
    a.calc = calc
    e = float(a.get_potential_energy())
    f = np.asarray(a.get_forces(), dtype=np.float64)
    s = None
    if any(a.pbc):
        try:
            s = voigt_6_to_full_3x3_stress(np.asarray(a.get_stress(voigt=True), dtype=np.float64))
        except (PropertyNotImplementedError, NotImplementedError, ValueError):
            s = None
    return e, f, s


def _make_dimer(sym_a: str, sym_b: str, dist: float, pbc: bool = False) -> Atoms:
    return Atoms([sym_a, sym_b], positions=[[10.0, 17.5, 17.5], [10.0 + dist, 17.5, 17.5]], cell=[40.0, 40.0, 40.0], pbc=pbc)


def _min_cell_angle_deg(cell: np.ndarray) -> float:
    norms = np.linalg.norm(cell, axis=1)
    if np.any(norms < 1e-6):
        return 0.0
    angles = []
    for i, j in ((0, 1), (1, 2), (0, 2)):
        cos_t = np.clip(abs(float(np.dot(cell[i], cell[j])) / (norms[i] * norms[j])), 0.0, 1.0)
        angles.append(float(np.degrees(np.arccos(cos_t))))
    return min(angles)


def fuzz_pairs_campaign(
    model_name: str,
    calc: Calculator,
    rng: np.random.Generator,
    pool: str = "common",
    budget: int = 12,
    size_consistency_fail_ev: float = 0.01,
) -> list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]]:
    """Adaptively sample periodic-table pairs and zoom into short-range black holes & additivity leaks."""
    elems = ELEMENT_POOLS.get(pool, ELEMENT_POOLS["common"])
    all_pairs = [(elems[i], elems[j]) for i in range(len(elems)) for j in range(i, len(elems))]
    n_pick = min(budget, len(all_pairs))
    chosen_idx = rng.choice(len(all_pairs), size=n_pick, replace=False)
    chosen = [all_pairs[int(i)] for i in chosen_idx]

    single_e: dict[str, float] = {}
    use_pbc = False

    def get_single(sym: str) -> float:
        nonlocal use_pbc
        if sym not in single_e:
            a = Atoms([sym], positions=[[17.5, 17.5, 17.5]], cell=[35.0, 35.0, 35.0], pbc=use_pbc)
            try:
                single_e[sym], _ = _eval_ef(a, calc)
            except Exception:
                use_pbc = True
                a.pbc = True
                single_e[sym], _ = _eval_ef(a, calc)
        return single_e[sym]

    results: list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]] = []

    for sym_a, sym_b in chosen:
        pair_label = f"{sym_a}-{sym_b}"
        try:
            ea = get_single(sym_a)
            eb = get_single(sym_b)
            d_far = _make_dimer(sym_a, sym_b, 16.0, pbc=use_pbc)
            e_far, _ = _eval_ef(d_far, calc)

            sc_err = abs(e_far - (ea + eb))
            if sc_err > size_consistency_fail_ev:
                hit = FuzzHit(
                    campaign="pairs",
                    check="far_field_size_consistency",
                    model=model_name,
                    structure=pair_label,
                    severity="FAIL",
                    metric_name="abs_additivity_err",
                    metric_value=sc_err,
                    threshold=size_consistency_fail_ev,
                    units="eV",
                    details={
                        "E_far_16A": round(e_far, 6),
                        "E_A_plus_E_B": round(ea + eb, 6),
                    },
                )
                results.append((hit, (d_far, None)))

            # Coarse scan from 0.50 A up to max(2.8, 1.4 * r_cov)
            r_cov = float(covalent_radii[atomic_numbers[sym_a]] + covalent_radii[atomic_numbers[sym_b]])
            r_short_cap = min(0.95, 0.75 * r_cov)
            r_coarse = np.unique(np.concatenate([
                np.linspace(0.50, max(0.70, r_short_cap), 6),
                np.linspace(max(0.75, r_short_cap), max(2.8, 1.4 * r_cov), 8),
            ]))
            e_coarse = np.array([_eval_ef(_make_dimer(sym_a, sym_b, float(r), pbc=use_pbc), calc)[0] - e_far for r in r_coarse])

            short_idx = np.where(r_coarse <= r_short_cap + 1e-9)[0]
            phys_mask = (r_coarse >= max(0.65, 0.60 * r_cov)) & (r_coarse <= 4.5)
            phys_min_e = float(np.min(e_coarse[phys_mask])) if np.any(phys_mask) else float(np.min(e_coarse))

            max_pos_slope = 0.0
            worst_interval: tuple[float, float] | None = None
            if len(short_idx) >= 2:
                slopes = np.diff(e_coarse[short_idx]) / np.diff(r_coarse[short_idx])
                best_k = int(np.argmax(slopes))
                max_pos_slope = float(slopes[best_k])
                worst_interval = (float(r_coarse[short_idx[best_k]]), float(r_coarse[short_idx[best_k + 1]]))

            sink_depth = phys_min_e - float(e_coarse[0])  # > 0 means short-range is LOWER than physical bond!

            # Adaptive refinement around worst short-range interval if anomalous
            if (max_pos_slope > 0.5 or sink_depth > 0.05) and worst_interval is not None:
                r_lo, r_hi = worst_interval
                r_fine = np.linspace(r_lo, r_hi, 7)
                e_fine = np.array([_eval_ef(_make_dimer(sym_a, sym_b, float(r), pbc=use_pbc), calc)[0] - e_far for r in r_fine])
                fine_slopes = np.diff(e_fine) / np.diff(r_fine)
                fk = int(np.argmax(fine_slopes))
                if float(fine_slopes[fk]) > max_pos_slope:
                    max_pos_slope = float(fine_slopes[fk])
                    r_lo, r_hi = float(r_fine[fk]), float(r_fine[fk + 1])

                d_a = _make_dimer(sym_a, sym_b, r_lo, pbc=use_pbc)
                d_b = _make_dimer(sym_a, sym_b, r_hi, pbc=use_pbc)
                hit = FuzzHit(
                    campaign="pairs",
                    check="short_range_black_hole",
                    model=model_name,
                    structure=pair_label,
                    severity="FAIL",
                    metric_name="max_short_range_dE_dr",
                    metric_value=max(max_pos_slope, sink_depth),
                    threshold=0.5,
                    units="eV/A",
                    details={
                        "r_cov_sum_A": round(r_cov, 3),
                        "worst_interval_A": [round(r_lo, 4), round(r_hi, 4)],
                        "max_pos_slope_eV_A": round(max_pos_slope, 4),
                        "E_bind_at_0.50A_eV": round(float(e_coarse[0]), 4),
                        "phys_min_E_bind_eV": round(phys_min_e, 4),
                    },
                )
                results.append((hit, (d_a, d_b)))
        except Exception:
            continue

    return results


def fuzz_cutoff_discontinuity_campaign(
    model_name: str,
    calc: Calculator,
    structures: dict[str, Atoms],
    rng: np.random.Generator,
    n_rays: int = 3,
    n_coarse_steps: int = 16,
    ray_length_a: float = 0.64,
    n_bisections: int = 6,
    jump_fail_ev_a: float = 0.05,
) -> list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]]:
    """Adaptively scan 3D atomic displacement rays and bisect to isolate cutoff/kNN force jumps.

    Smooth C^2 potentials have trapezoidal work error O(dt^2) and |dF| -> 0 as dt -> 0.
    Fixed-k kNN swaps or hard radial cutoffs produce a persistent force jump |F(t+) - F(t-)|
    that does NOT shrink as dt is bisected down to ~0.0006 A!
    """
    results: list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]] = []
    struct_items = list(structures.items())

    for ray_idx in range(min(n_rays, len(struct_items))):
        s_name, base = struct_items[ray_idx % len(struct_items)]
        atom_idx = int(rng.integers(0, len(base)))
        direction = rng.normal(0.0, 1.0, size=3)
        direction /= np.linalg.norm(direction)

        def eval_at(t: float) -> tuple[Atoms, float, np.ndarray]:
            a = base.copy()
            a.positions[atom_idx] += t * direction
            e, f = _eval_ef(a, calc)
            return a, e, f

        ts = np.linspace(0.0, ray_length_a, n_coarse_steps + 1)
        coarse = [eval_at(float(t)) for t in ts]

        # Score each coarse interval by trapezoidal energy-force residual + max force change
        scores = []
        for k in range(len(ts) - 1):
            dt = float(ts[k + 1] - ts[k])
            _, e1, f1 = coarse[k]
            _, e2, f2 = coarse[k + 1]
            # Trapezoidal work discrepancy normalized by dt (units: eV/A)
            f1_proj = float(np.dot(f1[atom_idx], direction))
            f2_proj = float(np.dot(f2[atom_idx], direction))
            work_err = abs((e2 - e1) + 0.5 * (f1_proj + f2_proj) * dt) / dt
            df_jump = float(np.max(np.abs(f2 - f1)))
            scores.append((work_err + 0.25 * df_jump, k, work_err, df_jump))

        scores.sort(key=lambda x: x[0], reverse=True)
        _, best_k, _, _ = scores[0]

        # Adaptive bisection zoom into the most suspicious interval [t_lo, t_hi]
        t_lo, t_hi = float(ts[best_k]), float(ts[best_k + 1])
        a_lo, e_lo, f_lo = coarse[best_k]
        a_hi, e_hi, f_hi = coarse[best_k + 1]

        for _ in range(n_bisections):
            t_mid = 0.5 * (t_lo + t_hi)
            a_mid, e_mid, f_mid = eval_at(t_mid)

            dt_half = 0.5 * (t_hi - t_lo)
            w_left = abs((e_mid - e_lo) + 0.5 * float(np.dot(f_lo[atom_idx] + f_mid[atom_idx], direction)) * dt_half) / dt_half
            w_right = abs((e_hi - e_mid) + 0.5 * float(np.dot(f_mid[atom_idx] + f_hi[atom_idx], direction)) * dt_half) / dt_half
            df_left = float(np.max(np.abs(f_mid - f_lo)))
            df_right = float(np.max(np.abs(f_hi - f_mid)))

            if (w_left + 0.25 * df_left) >= (w_right + 0.25 * df_right):
                t_hi, a_hi, e_hi, f_hi = t_mid, a_mid, e_mid, f_mid
            else:
                t_lo, a_lo, e_lo, f_lo = t_mid, a_mid, e_mid, f_mid

        dt_final = t_hi - t_lo
        df_final = float(np.max(np.abs(f_hi - f_lo)))
        de_final_mev = abs(e_hi - e_lo) * 1000.0
        work_err_final = abs(
            (e_hi - e_lo) + 0.5 * float(np.dot(f_lo[atom_idx] + f_hi[atom_idx], direction)) * dt_final
        ) / dt_final

        # After 6 bisections (dt ~ 0.000625 A), a smooth crystal force changes by < ~0.005 eV/A.
        # A jump > jump_fail_ev_a across dt < 0.001 A indicates a true kNN/cutoff discontinuity!
        if df_final > jump_fail_ev_a or work_err_final > jump_fail_ev_a:
            hit = FuzzHit(
                campaign="cutoff",
                check="neighbor_or_cutoff_discontinuity",
                model=model_name,
                structure=f"{s_name}_atom{atom_idx}",
                severity="FAIL",
                metric_name="force_jump_across_bisected_step",
                metric_value=max(df_final, work_err_final),
                threshold=jump_fail_ev_a,
                units="eV/A",
                details={
                    "dt_A": round(dt_final, 6),
                    "t_interval_A": [round(t_lo, 6), round(t_hi, 6)],
                    "max_force_jump_eV_A": round(df_final, 6),
                    "trap_work_err_eV_A": round(work_err_final, 6),
                    "dE_meV": round(de_final_mev, 4),
                    "atom_idx": atom_idx,
                },
            )
            results.append((hit, (a_lo, a_hi)))

    return results


def fuzz_cells_campaign(
    model_name: str,
    calc: Calculator,
    structures: dict[str, Atoms],
    rng: np.random.Generator,
    n_shears: int = 8,
    min_angle_deg: float = 15.0,
    force_fail_ev_a: float = 0.01,
    energy_fail_mev: float = 1.0,
) -> list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]]:
    """Adversarially escalate SL(3, Z) unimodular cell shears to break periodic neighbor lists."""
    results: list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]] = []

    for s_name, base in list(structures.items())[:4]:
        try:
            e0, f0, s0 = _eval_efs(base, calc)
        except Exception:
            continue
        e0_pa = e0 / len(base)

        M = np.eye(3, dtype=int)
        worst_metric = 0.0
        worst_atoms: Atoms | None = None
        worst_details: dict[str, Any] = {}

        for _ in range(n_shears):
            # Propose random elementary unimodular shear: row i += +/-1 * row j
            i, j = rng.choice(3, size=2, replace=False)
            step = int(rng.choice([-1, 1]))
            M_cand = M.copy()
            M_cand[i] += step * M_cand[j]
            cell_cand = M_cand @ base.cell.array
            ang = _min_cell_angle_deg(cell_cand)
            if ang < min_angle_deg:
                continue
            M = M_cand
            a_skew = base.copy()
            a_skew.set_cell(cell_cand, scale_atoms=False)
            a_skew.wrap()

            try:
                e1, f1, s1 = _eval_efs(a_skew, calc)
                de_mev = abs(e1 / len(a_skew) - e0_pa) * 1000.0
                df_max = float(np.max(np.abs(f1 - f0)))
                ds_gpa = (
                    float(np.max(np.abs(s1 - s0)) * EV_A3_TO_GPA)
                    if (s1 is not None and s0 is not None)
                    else 0.0
                )
                score = max(df_max, de_mev / 100.0)
                if score > worst_metric:
                    worst_metric = score
                    worst_atoms = a_skew
                    worst_details = {
                        "unimodular_M": M.tolist(),
                        "min_cell_angle_deg": round(ang, 2),
                        "dE_meV_per_atom": round(de_mev, 6),
                        "max_dF_eV_per_A": round(df_max, 6),
                        "max_dStress_GPa": round(ds_gpa, 6),
                    }
            except Exception as exc:
                worst_metric = float("inf")
                worst_atoms = a_skew
                worst_details = {
                    "unimodular_M": M.tolist(),
                    "min_cell_angle_deg": round(ang, 2),
                    "error": repr(exc),
                }
                break

        if worst_atoms is not None and (
            worst_details.get("error")
            or worst_details.get("max_dF_eV_per_A", 0.0) > force_fail_ev_a
            or worst_details.get("dE_meV_per_atom", 0.0) > energy_fail_mev
        ):
            val = float(worst_details.get("max_dF_eV_per_A", 999.0))
            hit = FuzzHit(
                campaign="cells",
                check="adversarial_unimodular_shear",
                model=model_name,
                structure=s_name,
                severity="FAIL",
                metric_name="max_dF_skewed_cell",
                metric_value=val,
                threshold=force_fail_ev_a,
                units="eV/A",
                details=worst_details,
            )
            results.append((hit, (base, worst_atoms)))

    return results


def run_fuzz_campaign(
    model_name: str | None = None,
    calc: Calculator | None = None,
    custom_spec: str | None = None,
    campaigns: list[str] | None = None,
    pool: str = "common",
    subset: str = "fast",
    budget: int = 12,
    device: str = "cpu",
    seed: int = 42,
    output_dir: Path | None = None,
    max_reproducers: int = 10,
) -> dict[str, Any]:
    """Run adaptive fuzz campaigns on one model and emit ranked standalone .py reproducers."""
    if calc is None:
        if custom_spec:
            model_name, calc = load_custom_calculator(custom_spec, device=device)
        elif model_name:
            calc = load_calculator(model_name, device=device)
        else:
            raise ValueError("Provide model_name, custom_spec, or calc.")
    resolved_name = model_name or "custom"

    selected = campaigns or ALL_CAMPAIGNS
    rng = np.random.default_rng(seed)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    pristine = get_seed_crystals(subset=subset)
    rattled = get_rattled_variants(pristine, rng=rng)

    raw_hits: list[tuple[FuzzHit, tuple[Atoms, Atoms | None]]] = []
    if "pairs" in selected:
        raw_hits.extend(fuzz_pairs_campaign(resolved_name, calc, rng=rng, pool=pool, budget=budget))
    if "cutoff" in selected:
        raw_hits.extend(
            fuzz_cutoff_discontinuity_campaign(
                resolved_name, calc, rattled, rng=rng, n_rays=min(4, max(2, budget // 3))
            )
        )
    if "cells" in selected:
        raw_hits.extend(
            fuzz_cells_campaign(resolved_name, calc, rattled, rng=rng, n_shears=max(6, budget))
        )

    # Sort hits by relative severity ratio (metric_value / threshold) descending
    raw_hits.sort(key=lambda x: x[0].metric_value / max(x[0].threshold, 1e-12), reverse=True)

    fuzz_dir = (output_dir / f"fuzz_{resolved_name}_{ts}") if output_dir else None
    repro_dir = (fuzz_dir / "reproducers") if fuzz_dir else None

    hits_out: list[FuzzHit] = []
    for idx, (hit, atoms_pair) in enumerate(raw_hits, start=1):
        if repro_dir is not None and idx <= max_reproducers:
            ext_p, py_p = write_standalone_reproducer(
                out_dir=repro_dir,
                rank=idx,
                campaign=hit.campaign,
                model_name=resolved_name,
                check=hit.check,
                structure_label=hit.structure,
                metric_name=hit.metric_name,
                metric_value=hit.metric_value,
                units=hit.units,
                atoms_pair=atoms_pair,
                details=hit.details,
                custom_spec=custom_spec,
            )
            hit.extxyz_file = ext_p
            hit.reproducer_py = py_p
        hits_out.append(hit)

    summary = {
        "timestamp": ts,
        "model": resolved_name,
        "campaigns": selected,
        "pool": pool,
        "budget": budget,
        "seed": seed,
        "n_hits": len(hits_out),
        "hits": [h.to_dict() for h in hits_out],
        "output_dir": str(fuzz_dir) if fuzz_dir else None,
    }

    if fuzz_dir is not None:
        fuzz_dir.mkdir(parents=True, exist_ok=True)
        (fuzz_dir / "fuzz_report.json").write_text(json.dumps(summary, indent=2))
        md_lines = [
            f"# mlip-fuzz Adaptive Fuzz Report: `{resolved_name}` ({ts})",
            "",
            f"- **Campaigns:** {', '.join(selected)} | **Pool:** `{pool}` | **Budget:** `{budget}` | **Seed:** `{seed}`",
            f"- **Total Violations Found:** **{len(hits_out)}**",
            "",
        ]
        if hits_out:
            md_lines.append("| # | Campaign | Check | Structure | Metric | Reproducer |")
            md_lines.append("|---:|---|---|---|---:|---|")
            for idx, h in enumerate(hits_out, start=1):
                rep = Path(h.reproducer_py).name if h.reproducer_py else "—"
                md_lines.append(
                    f"| {idx} | `{h.campaign}` | `{h.check}` | `{h.structure}` | **{h.metric_value:.5g} {h.units}** | `{rep}` |"
                )
        else:
            md_lines.append("No invariant violations discovered within budget.")
        (fuzz_dir / "fuzz_report.md").write_text("\n".join(md_lines) + "\n")

    return summary
