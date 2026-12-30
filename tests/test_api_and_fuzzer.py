"""Tests for the Python API, custom --calc loader, adaptive fuzzer, and .py reproducer generator."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT

import mlip_fuzz
from mlip_fuzz.calculators import load_custom_calculator
from mlip_fuzz.cli import main
from mlip_fuzz.fuzzer import run_fuzz_campaign


class DeliberatelyDiscontinuousCutoffCalc(Calculator):
    """Harmonic crystal potential with an unsmoothed hard step jump when any atom crosses a 0.25 A shell."""

    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy", "forces"), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        pos = atoms.get_positions()
        # Smooth quadratic baseline + hard step discontinuity whenever x-coordinate of any atom crosses 0.25 mod 0.50
        phase = np.mod(pos[:, 0], 0.50)
        jumped = phase > 0.25
        step_e = 0.40 * float(np.sum(jumped))
        extra_f = np.zeros_like(pos)
        extra_f[jumped, 0] = 1.5
        self.results["energy"] = float(0.05 * np.sum(pos**2) + step_e)
        self.results["forces"] = -0.10 * pos + extra_f


def test_python_api_audit_and_assert_pass_on_emt():
    report = mlip_fuzz.assert_physical_invariants(
        EMT(),
        name="my-emt",
        oracles=["representation", "conservation", "symmetry", "locality"],
        subset="emt",
    )
    assert report.summary_counts()["FAIL"] == 0
    assert report.summary_counts()["ERROR"] == 0


def test_python_api_assert_fails_with_clear_message():
    from test_reference_calculators import DeliberatelyNonLocalCalc

    with pytest.raises(AssertionError, match="Physical invariant check failed"):
        mlip_fuzz.assert_physical_invariants(
            DeliberatelyNonLocalCalc(),
            name="broken-nonlocal",
            oracles=["locality"],
            subset="fast",
        )


def test_custom_calculator_file_loader_and_cli(tmp_path: Path):
    calc_file = tmp_path / "my_custom_calc.py"
    calc_file.write_text(
        "from ase.calculators.emt import EMT\n"
        "def make_calc(device='cpu'):\n"
        "    return EMT()\n"
    )
    name, calc = load_custom_calculator(f"custom-emt={calc_file}:make_calc")
    assert name == "custom-emt"
    assert isinstance(calc, EMT)

    rc = main([
        "audit",
        "--calc",
        f"custom-emt={calc_file}:make_calc",
        "--oracles",
        "representation,locality",
        "--subset",
        "emt",
        "--out",
        str(tmp_path / "out"),
    ])
    assert rc == 0


def test_adaptive_fuzzer_zero_false_positives_on_exact_baselines(tmp_path: Path):
    # Smooth EMT has zero cutoff discontinuities and zero unimodular-cell shear violations
    summary_emt = run_fuzz_campaign(
        model_name="emt",
        campaigns=["cutoff", "cells"],
        pool="emt",
        subset="emt",
        budget=6,
        seed=42,
        output_dir=tmp_path,
    )
    assert summary_emt["n_hits"] == 0, summary_emt["hits"]

    # Smooth Lennard-Jones has zero short-range repulsion black holes or additivity leaks
    summary_lj = run_fuzz_campaign(
        model_name="lj",
        campaigns=["pairs"],
        pool="emt",
        subset="emt",
        budget=4,
        seed=42,
        output_dir=tmp_path,
    )
    assert summary_lj["n_hits"] == 0, summary_lj["hits"]


def test_adaptive_fuzzer_bisects_discontinuity_and_writes_reproducer(tmp_path: Path):
    calc = DeliberatelyDiscontinuousCutoffCalc()

    summary = run_fuzz_campaign(
        model_name="broken-cutoff",
        calc=calc,
        campaigns=["cutoff"],
        subset="emt",
        budget=6,
        seed=42,
        output_dir=tmp_path,
    )
    assert summary["n_hits"] >= 1
    hit = summary["hits"][0]
    assert hit["campaign"] == "cutoff"
    assert hit["details"]["dt_A"] < 0.002  # bisection zoomed to sub-0.002 A precision!
    assert hit["reproducer_py"] is not None
    py_file = Path(hit["reproducer_py"])
    assert py_file.is_file()
    assert "Atoms(" in py_file.read_text()
    assert Path(hit["extxyz_file"]).is_file()
