"""Self-verification tests: exact analytical potentials must pass all physical invariants."""

from __future__ import annotations

import numpy as np
from ase.build import bulk
from ase.calculators.calculator import Calculator, all_changes

from mlip_fuzz.calculators import load_calculator
from mlip_fuzz.oracles.conservation import run_conservation_oracle
from mlip_fuzz.oracles.dissociation import run_dissociation_oracle
from mlip_fuzz.oracles.locality import run_locality_oracle
from mlip_fuzz.oracles.representation import run_representation_oracle
from mlip_fuzz.oracles.symmetry import run_symmetry_oracle
from mlip_fuzz.seeds import get_rattled_variants, get_seed_crystals


class DeliberatelyNonConservativeCalc(Calculator):
    """Synthetic broken potential (curl(F) != 0) to prove our fuzzer catches real bugs."""

    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy", "forces"), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        pos = atoms.get_positions()
        # Harmonic energy E = 0.5 * sum(r^2), but add a curl force (-y, x, 0) on atom 0!
        self.results["energy"] = float(0.5 * np.sum(pos**2))
        forces = -pos.copy()
        forces[0, 0] += -5.0 * pos[0, 1]
        forces[0, 1] += 5.0 * pos[0, 0]
        # Keep net force 0 by opposing atom 1
        if len(atoms) > 1:
            forces[1] -= forces.sum(axis=0)
        self.results["forces"] = forces


def test_emt_passes_representation_conservation_symmetry():
    """ASE EMT is smooth, conservative, and equivariant — zero false positives allowed."""
    rng = np.random.default_rng(7)
    calc = load_calculator("emt")
    pristine = {"Cu_fcc": get_seed_crystals("emt")["Cu_fcc"], "Cu3Au_L12": get_seed_crystals("emt")["Cu3Au_L12"]}
    rattled = get_rattled_variants(pristine, rng=rng)

    rep = run_representation_oracle("emt", calc, rattled, rng=rng)
    assert rep, "Expected representation findings"
    assert all(f.status == "PASS" for f in rep), [f for f in rep if f.status != "PASS"]

    cons = run_conservation_oracle("emt", calc, rattled)
    assert cons, "Expected conservation findings"
    assert all(f.status == "PASS" for f in cons), [f for f in cons if f.status != "PASS"]

    sym = run_symmetry_oracle("emt", calc, pristine)
    assert sym, "Expected symmetry findings"
    assert all(f.status == "PASS" for f in sym), [f for f in sym if f.status != "PASS"]


def test_lj_passes_dissociation_and_conservation():
    """Smooth Lennard-Jones must pass far-field additivity, short-range repulsion, and locality."""
    calc = load_calculator("lj")
    dissoc = run_dissociation_oracle("lj", calc, [("Ar", "Ar")])
    assert dissoc
    assert all(f.status == "PASS" for f in dissoc), [f for f in dissoc if f.status != "PASS"]

    loc = run_locality_oracle("lj", calc, subset="emt")
    assert loc
    assert all(f.status == "PASS" for f in loc), [f for f in loc if f.status != "PASS"]


class DeliberatelyNonLocalCalc(Calculator):
    """Synthetic mean-pooled nonlinear energy potential E = N * (mean(e_i))^2 to test locality oracle."""

    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy", "forces"), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        pos = atoms.get_positions()
        n = len(atoms)
        # Pairwise short-range (rc=4.0 A) local feature per atom: e_i = sum_{j!=i, r<4} (r_ij - 2.5)^2
        diff = pos[:, None, :] - pos[None, :, :]
        dist = np.linalg.norm(diff, axis=-1)
        mask = (dist > 1e-8) & (dist < 4.0)
        e_node = np.sum(np.where(mask, (dist - 2.5) ** 2, 0.0), axis=1) + 1.0
        mean_e = float(np.mean(e_node))
        # Non-extensive energy E = N * mean_e^2 -> dE/dr_k = 2 * mean_e * sum_i de_i/dr_k
        self.results["energy"] = float(n * (mean_e**2))

        # Analytical gradient of sum_i e_i with respect to positions
        safe_dist = np.where(mask, dist, 1.0)
        coeff = np.where(mask, 2.0 * (dist - 2.5) / safe_dist, 0.0)
        # Each pair (i,j) appears twice in sum_i e_i, so d(sum e)/dr_i = 2 * sum_j coeff_ij * (r_i - r_j)
        grad_sum_e = 2.0 * np.sum(coeff[:, :, None] * diff, axis=1)
        self.results["forces"] = -(2.0 * mean_e) * grad_sum_e


def test_fuzzer_catches_non_conservative_potential():
    """Prove our conservation oracle catches a synthetic non-conservative force field."""
    rng = np.random.default_rng(1)
    calc = DeliberatelyNonConservativeCalc()
    a = bulk("Cu", "fcc", a=3.6).repeat((2, 1, 1))
    a.positions += rng.normal(0, 0.1, size=a.positions.shape)

    cons = run_conservation_oracle("broken_curl", calc, {"Cu_test": a})
    by_check = {f.check: f for f in cons}
    assert by_check["fd_force_consistency"].status == "FAIL"
    assert by_check["closed_loop_work"].status == "FAIL"


def test_fuzzer_catches_non_local_mean_pooled_potential():
    """Prove our locality oracle catches a synthetic mean-pooled nonlinear energy head."""
    calc = DeliberatelyNonLocalCalc()
    loc = run_locality_oracle("broken_nonlocal", calc, subset="fast")
    by_check = {f.check: f for f in loc}
    assert by_check["spectator_force_coupling"].status == "FAIL"
    assert by_check["remote_perturbation_coupling"].status == "FAIL"
