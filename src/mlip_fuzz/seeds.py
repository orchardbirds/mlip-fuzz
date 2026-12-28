"""Curated deterministic seed crystal, slab, and molecular structures."""

from __future__ import annotations

import numpy as np
from ase import Atoms
from ase.build import bulk
from ase.spacegroup import crystal


def get_seed_crystals(subset: str = "standard") -> dict[str, Atoms]:
    """Return a curated dictionary of diverse inorganic crystal prototypes.

    Args:
        subset: "emt" (only elements supported by ASE EMT: Al, Cu, Ag, Au, Ni, Pd, Pt),
                "fast" (6 diverse crystals across bonding types),
                "standard" (12 diverse crystals including oxides, halides, spinels, layered).
    """
    emt_seeds: dict[str, Atoms] = {
        "Cu_fcc": bulk("Cu", "fcc", a=3.615, cubic=False),
        "Al_fcc": bulk("Al", "fcc", a=4.05, cubic=False),
        "Au_fcc": bulk("Au", "fcc", a=4.078, cubic=False),
        "Ni_fcc": bulk("Ni", "fcc", a=3.524, cubic=False),
        "Pt_fcc": bulk("Pt", "fcc", a=3.924, cubic=False),
        "Cu3Au_L12": crystal(
            ["Au", "Cu"],
            basis=[(0.0, 0.0, 0.0), (0.0, 0.5, 0.5)],
            spacegroup=221,
            cellpar=[3.75, 3.75, 3.75, 90, 90, 90],
        ),
    }
    if subset == "emt":
        return emt_seeds

    fast_seeds: dict[str, Atoms] = {
        "Cu_fcc": bulk("Cu", "fcc", a=3.615, cubic=False),
        "Si_diamond": bulk("Si", "diamond", a=5.431, cubic=False),
        "NaCl_rocksalt": bulk("NaCl", "rocksalt", a=5.64, cubic=False),
        "MgO_rocksalt": bulk("MgO", "rocksalt", a=4.212, cubic=False),
        "SrTiO3_perovskite": crystal(
            ["Sr", "Ti", "O"],
            basis=[(0.0, 0.0, 0.0), (0.5, 0.5, 0.5), (0.5, 0.5, 0.0)],
            spacegroup=221,
            cellpar=[3.905, 3.905, 3.905, 90, 90, 90],
        ),
        "TiO2_rutile": crystal(
            ["Ti", "O"],
            basis=[(0.0, 0.0, 0.0), (0.305, 0.305, 0.0)],
            spacegroup=136,
            cellpar=[4.594, 4.594, 2.959, 90, 90, 90],
        ),
    }
    if subset == "fast":
        return fast_seeds

    standard_seeds: dict[str, Atoms] = {
        **fast_seeds,
        "Fe_bcc": bulk("Fe", "bcc", a=2.866, cubic=False),
        "GaAs_zincblende": bulk("GaAs", "zincblende", a=5.653, cubic=False),
        "CaF2_fluorite": crystal(
            ["Ca", "F"],
            basis=[(0.0, 0.0, 0.0), (0.25, 0.25, 0.25)],
            spacegroup=225,
            cellpar=[5.463, 5.463, 5.463, 90, 90, 90],
        ),
        "Al2O3_corundum": crystal(
            ["Al", "O"],
            basis=[(0.0, 0.0, 0.352), (0.306, 0.0, 0.25)],
            spacegroup=167,
            cellpar=[4.759, 4.759, 12.991, 90, 90, 120],
        ),
        "MgAl2O4_spinel": crystal(
            ["Mg", "Al", "O"],
            basis=[(0.125, 0.125, 0.125), (0.5, 0.5, 0.5), (0.262, 0.262, 0.262)],
            spacegroup=227,
            cellpar=[8.083, 8.083, 8.083, 90, 90, 90],
        ),
        "Graphite_hex": crystal(
            ["C", "C"],
            basis=[(0.0, 0.0, 0.25), (1.0 / 3.0, 2.0 / 3.0, 0.25)],
            spacegroup=194,
            cellpar=[2.464, 2.464, 6.711, 90, 90, 120],
        ),
    }
    return standard_seeds


def get_rattled_variants(
    seeds: dict[str, Atoms],
    rng: np.random.Generator,
    stdev: float = 0.08,
    strain_scale: float = 0.03,
) -> dict[str, Atoms]:
    """Create non-equilibrium rattled + strained variants for differential & conservation tests.

    Rattling breaks high-symmetry zero-force cancelation so forces and stresses are non-trivial.
    """
    variants: dict[str, Atoms] = {}
    for name, atoms in seeds.items():
        # Use a 2x2x2 supercell if primitive cell has <= 2 atoms so forces are rich
        if len(atoms) <= 2:
            a = atoms.repeat((2, 2, 2))
        else:
            a = atoms.copy()

        # Apply small random symmetric strain
        raw = rng.normal(0.0, strain_scale, size=(3, 3))
        strain = 0.5 * (raw + raw.T)
        new_cell = a.cell.array @ (np.eye(3) + strain)
        a.set_cell(new_cell, scale_atoms=True)

        # Rattle atomic positions
        disp = rng.normal(0.0, stdev, size=a.positions.shape)
        disp -= disp.mean(axis=0, keepdims=True)
        a.positions += disp
        a.wrap()
        variants[f"{name}_rattled"] = a
    return variants


def get_dimer_pairs(subset: str = "standard") -> list[tuple[str, str]]:
    """Return chemically diverse atom pairs for dissociation & short-range repulsion scans."""
    if subset == "emt":
        return [("Cu", "Cu"), ("Al", "Al"), ("Cu", "Au"), ("Ni", "Pt")]
    if subset == "fast":
        return [
            ("H", "H"),
            ("O", "O"),
            ("Si", "O"),
            ("Li", "F"),
            ("Fe", "O"),
            ("Cu", "O"),
        ]
    return [
        ("H", "H"),
        ("C", "C"),
        ("N", "N"),
        ("O", "O"),
        ("F", "F"),
        ("Si", "Si"),
        ("Si", "O"),
        ("Li", "F"),
        ("Na", "Cl"),
        ("Fe", "O"),
        ("Ti", "O"),
        ("Cu", "F"),
        ("Al", "O"),
        ("C", "F"),
    ]
