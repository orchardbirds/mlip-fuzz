"""Standalone minimal Python reproducer script generator for fuzz findings."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from ase import Atoms
from ase.io import write as ase_write


def _atoms_literal(atoms: Atoms, var_name: str = "atoms") -> str:
    syms = list(atoms.get_chemical_symbols())
    pos = [[round(float(c), 10) for c in row] for row in atoms.positions]
    cell = [[round(float(c), 10) for c in row] for row in atoms.cell.array]
    pbc = [bool(x) for x in atoms.pbc]
    return (
        f"{var_name} = Atoms(\n"
        f"    symbols={syms!r},\n"
        f"    positions={pos!r},\n"
        f"    cell={cell!r},\n"
        f"    pbc={pbc!r},\n"
        f")"
    )


def _calc_loader_snippet(model_name: str, custom_spec: str | None = None) -> str:
    if custom_spec:
        return (
            f"from mlip_fuzz.calculators import load_custom_calculator\n"
            f"_, calc = load_custom_calculator({custom_spec!r}, device='cpu')"
        )
    return (
        f"from mlip_fuzz.calculators import load_calculator\n"
        f"calc = load_calculator({model_name!r}, device='cpu')"
    )


def write_standalone_reproducer(
    out_dir: Path,
    rank: int,
    campaign: str,
    model_name: str,
    check: str,
    structure_label: str,
    metric_name: str,
    metric_value: float,
    units: str,
    atoms_pair: tuple[Atoms, Atoms | None],
    details: dict[str, Any],
    custom_spec: str | None = None,
) -> tuple[str, str]:
    """Write both an .extxyz geometry and a self-contained runnable .py bug reproducer."""
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_model = model_name.replace("/", "_").replace(":", "_").replace(" ", "_")
    safe_struct = structure_label.replace("/", "_").replace(" ", "_")
    stem = f"repro_{rank:02d}_{campaign}_{safe_model}_{safe_struct}"

    extxyz_path = out_dir / f"{stem}.extxyz"
    a1, a2 = atoms_pair
    frames = [a1] if a2 is None else [a1, a2]
    ase_write(str(extxyz_path), frames, format="extxyz")

    py_path = out_dir / f"{stem}.py"
    header = (
        f'"""Auto-generated minimal reproducer from mlip-fuzz ({campaign} / {check}).\n\n'
        f"Model:     {model_name}\n"
        f"Structure: {structure_label}\n"
        f"Violation: {metric_name} = {metric_value:.6g} {units}\n"
        f"Details:   {details}\n"
        f'"""\n\n'
        f"import numpy as np\n"
        f"from ase import Atoms\n\n"
        f"{_calc_loader_snippet(model_name, custom_spec)}\n\n"
        f"{_atoms_literal(a1, 'atoms_a')}\n"
    )

    if a2 is not None:
        body = (
            f"\n{_atoms_literal(a2, 'atoms_b')}\n\n"
            "atoms_a.calc = calc\n"
            "e_a = float(atoms_a.get_potential_energy())\n"
            "f_a = np.asarray(atoms_a.get_forces(), dtype=np.float64)\n\n"
            "atoms_b.calc = calc\n"
            "e_b = float(atoms_b.get_potential_energy())\n"
            "f_b = np.asarray(atoms_b.get_forces(), dtype=np.float64)\n\n"
            "print(f'E_a = {e_a:.8f} eV, E_b = {e_b:.8f} eV, |dE| = {abs(e_b - e_a):.6g} eV')\n"
            "print(f'max |F_b - F_a| = {np.max(np.abs(f_b - f_a)):.6g} eV/A')\n"
            f"print('Reported finding:', {details!r})\n"
        )
    else:
        body = (
            "\natoms_a.calc = calc\n"
            "e_a = float(atoms_a.get_potential_energy())\n"
            "f_a = np.asarray(atoms_a.get_forces(), dtype=np.float64)\n"
            "print(f'E = {e_a:.8f} eV, max |F| = {np.max(np.abs(f_a)):.6g} eV/A')\n"
            f"print('Reported finding:', {details!r})\n"
        )

    py_path.write_text(header + body)
    return str(extxyz_path), str(py_path)
