# `mlip-fuzz`

[![CI](https://github.com/orchardbirds/mlip-fuzz/actions/workflows/ci.yml/badge.svg)](https://github.com/orchardbirds/mlip-fuzz/actions/workflows/ci.yml)
[![Python 3.11–3.12](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Deterministic, zero-DFT metamorphic & differential fuzzer for Universal Machine Learning Interatomic Potentials (uMLIPs).**

Static DFT leaderboards (energy/force MAE on near-equilibrium test sets) routinely miss severe physical-law violations hidden in the tails of configurational space—symmetry erasure, non-conservative stresses, short-range repulsive "black holes", `O(3)` parity leaks, fixed-`k` kNN cutoff discontinuities, `1/N` pair-repulsion dilution, and non-local force coupling across empty vacuum.

`mlip-fuzz` audits and adaptively fuzzes **any** `ase.calculators.calculator.Calculator` against **6 zero-DFT physical and cross-model oracles** on a laptop (tested on Apple M3 CPU in under 4 minutes across 8 models) and automatically emits minimal `.extxyz` + standalone `.py` bug reproducers.

---

## Cross-Ecosystem Scorecard (12 Models, 1,374 Zero-DFT Checks)

![mlip-fuzz 12-Model Physical Invariants Scorecard](benchmarks/scorecard_heatmap.svg)

Audited on Apple M3 CPU (`seed=42`, `--subset fast`, 6 uMLIP families: **MACE, SevenNet, MatterSim, CHGNet, PET-MAD, Orb v3 / OrbMol**). Full scorecard: [`benchmarks/ecosystem_scorecard.md`](benchmarks/ecosystem_scorecard.md) · Root-cause deep dive: [`benchmarks/orb_v3_locality_investigation.md`](benchmarks/orb_v3_locality_investigation.md) · Downstream catalysis & defect impact: [`benchmarks/downstream_impact.md`](benchmarks/downstream_impact.md).

### Key Bugs & Architectural Trade-Offs Surfaced Automatically
- **Cleanest physical-invariant leaders:** **`mace-mpa-0`** (`104/104 PASS`, `0 FAIL`), **`sevennet-mf-ompa`** (`102 PASS, 1 WARN, 1 FAIL` — fixes `sevennet-0`'s `O(3)` parity leak down to `5e-6 eV/Å`, leaving one short-range `Li-F` sink at `-19.6 eV`), **`mattersim-1m`** (`103/104 PASS`), and **`mattersim-5m`** (`100 PASS, 2 WARN, 2 FAIL` — adds a spurious `+1.33 eV` positive-energy pocket on `Fe-O` at `3.5 Å`).
- **Zero-edge, zero-ZBL non-local force coupling in `orb-v3` & `orbmol-v2`:** In `orb-v3-conservative`, `EnergyHead` mean-pools node latents *before* a nonlinear `SiLU` MLP (`E = N · MLP(mean_i(h_i))`), causing a disconnected `Cu₃₂` cluster **60 Å away** (`0` edges, `E_ZBL = 0`) to shift `Si-O` (`2.00 Å`) forces by **0.147 eV/Å (2.10%)** (`6.82 meV/Å` remote-strain coupling). In **`orbmol-v2`** (May 2026 molecular/polymer model), `ZBLBasis(sum)` completely fixes `1/N` repulsion dilution (`0.7%`, PASS) and supercell drift—yet global charge-neutrality projection across disconnected neutral singlet subsystems still causes a **`0.329 eV/Å` (`3.72%`)** vacuum force shift and **`103.5 meV/Å`** remote-strain coupling across 60 Å! *(Note: `orbmol-v2` is trained on OMol25/OPoly26 molecules/polymers, so its inorganic bulk crystal errors reflect domain shift.)*
- **`1/N` vanishing ZBL pair repulsion in `orb-v3-conservative-*`:** All five `orb_v3_conservative_*` checkpoints apply `node_aggregation="mean"` to `ZBLBasis` while adding it to total energy, causing supercell non-invariance on `TiO₂` (`1/N` drift) and an **86.1% drop** in close-contact `Si-O` (`0.70 Å`) repulsive force when adding 48 isolated `He` spectators (**9.4× drop** with 198 `He`).
- **Unconstrained transformer equivariance & symmetry trade-offs (`pet-mad-s` v2.0.0 & `orb-v3-conservative-20`):** **`pet-mad-s`** passes conservation (`24/24`), dissociation (`18/18`), locality (`3/3`), and all cell/supercell checks `100%`, but without rotational averaging exhibits up to `33.8 meV/Å` `SE(3)`/`O(3)` drift, Wyckoff zero-force leaks (`2.7–10.9 meV/Å`), and erases rutile `TiO₂` symmetry (`136 P4₂/mnm → 8 Cm`). Meanwhile **`orb-v3-conservative-20`** (fixed `k=20` kNN) truncates equidistant crystal shells, collapsing diamond Si (`227 Fd-3m → 166 R-3m`) and rutile `TiO₂` (`136 P4₂/mnm → 7 Pc`).
- **Short-range repulsive "black holes":** `mace-mp-small` (`Si-O`: `-303.3 eV` at `0.55 Å`), `sevennet-mf-ompa` (`Li-F`: `-19.6 eV`), `sevennet-0` (`Cu-O`: `-8.15 eV`), and `chgnet` (5/6 dimers). Notably, **`mace-mpa-0`** and **`pet-mad-s`** passed all 18/18 dissociation checks cleanly.
- **Downstream catalysis & defect impact ([`benchmarks/downstream_impact.md`](benchmarks/downstream_impact.md)):** On a converged `4×4×5` Cu(111) slab with 16 Å vacuum, `orb-v3-conservative` shifts the intramolecular force on a floating gas-phase CO molecule by **67.89 meV/Å** (getting *worse* as the slab grows from `3×3×4` → `4×4×5`) and causes a **9.5–14.5 meV** mismatch between separated vs. in-box adsorption energy definitions (`mace-mpa-0`: `0.0000 meV`, `0.0000 meV/Å`). On a `4×4×4` Si monovacancy, `orb-v3-*` breaks exact `T_d` nearest-neighbor force symmetry by **3.1–12.8 meV/Å** (`mace-mpa-0`: `0.0000 meV/Å`).
- **`O(3)` mirror-parity leak in `sevennet-0` (fixed in `sevennet-mf-ompa`):** `sevennet-0` passes `SE(3)` rotations cleanly but shows up to `9.68 meV/Å` discrepancy under improper mirror reflection (`o3_mirror_reflection`); `sevennet-mf-ompa` eliminates this (`4.98e-6 eV/Å`).

---

## Use It on Your Own MLIP (2 Lines of Python or CLI)

### 1. Drop into `pytest` for Your Own Model
```python
import mlip_fuzz

def test_my_mlip_physical_invariants():
    calc = load_my_custom_ase_calculator()
    mlip_fuzz.assert_physical_invariants(calc, name="my-mlip", subset="fast")
```

### 2. Audit Any Custom Calculator from the CLI (No Forking Needed)
```bash
# Point --calc at any module:factory or local_file.py:factory returning an ASE Calculator
uv run mlip-fuzz audit \
  --calc my-model=path/to/my_calc.py:make_calculator \
  --models mace-mpa-0 \
  --oracles representation,conservation,symmetry,dissociation,locality,differential
```

### 3. Run the Adaptive Fuzzer (`mlip-fuzz fuzz`)
Actively hunts for worst-case failures across random periodic-table element pairs, 3D ray-bisection cutoff/kNN discontinuities (`< 0.001 Å` precision), and adversarial `SL(3, Z)` unimodular skewed cells—and writes **self-contained runnable `.py` bug reproducers**:

```bash
uv run mlip-fuzz fuzz \
  --model orb-v3-conservative-20 \
  --campaigns pairs,cutoff,cells \
  --pool common \
  --budget 10
```

> Example live catch (`44s` on Apple M3 CPU): `mlip-fuzz fuzz` automatically bisected a **`0.000625 Å`** displacement of a single Si atom in `orb-v3-conservative-20` that causes a **`10.07 meV` energy jump** (`7.29 eV/Å` trapezoidal work discontinuity, `21.5 meV/Å` force jump) when the 20th and 21st kNN neighbors swap (`mace-mpa-0`: `0` violations).

---

## The 6 Zero-DFT Oracles

| Oracle | What It Audits |
|---|---|
| `representation` | Unimodular skewed cells (`det(M)=1`), `2×1×1` supercells, unwrapped PBC lattice shifts, fractional wraps, `SE(3)` rotations/translations, atom permutations, and `O(3)` mirror reflections. |
| `conservation` | Newton's 3rd law (`Σ F = 0`), analytical vs. finite-difference forces (`-ΔE/Δr`), analytical vs. finite-difference Voigt stress (`(1/V) dE/dε`), and closed-loop path work (`∮ F·dr = 0`). |
| `dissociation` | Far-field size-consistency (`E(A + B @ 16 Å) == E(A) + E(B)`), short-range repulsive wall collapse ("black holes"), and spurious bound-above-dissociation local minima. |
| `symmetry` | Exact Wyckoff zero-force symmetry checks and `spglib` space-group preservation + volume collapse under `FrechetCellFilter` + `LBFGS` relaxation. |
| `locality` | Kohn's nearsightedness: 60 Å empty-vacuum spectator force coupling, remote-strain cross-Hessian leakage (`∂F_A / ∂r_B`), and `1/N` short-range pair-repulsion dilution. |
| `differential` | Pairwise cross-model disagreement mining (`max |ΔF|`, force RMSE, `max |Δσ|`) over built-in or user-supplied CIF/extxyz corpora—pinpointing where foundation models contradict each other without DFT. |

---

## Quickstart & Reproducing the 8-Model Scorecard

Requires Python 3.11–3.12 and [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Install base dependencies + test suite
uv sync --python 3.12 --extra dev

# 2. Self-verify oracles & adaptive fuzzer on exact analytical ASE potentials
uv run pytest -v

# 3. Install optional uMLIP extras and audit
uv sync --python 3.12 --extra dev --extra mace --extra orb --extra sevennet --extra chgnet

uv run mlip-fuzz audit \
  --models mace-mp-small,mace-mpa-0,sevennet-0,chgnet,orb-v3-conservative,orb-v3-conservative-20,orb-v3-direct \
  --subset fast \
  --device cpu \
  --out reports/ecosystem_main
```

> **Note on `mattersim` (`e3nn >= 0.5` vs `mace-torch` `e3nn == 0.4.4`):** Run MatterSim in an isolated environment and merge both JSON reports with `mlip-fuzz scorecard`:
>
> ```bash
> uv venv .venv-mattersim --python 3.12
> uv pip install --python .venv-mattersim/bin/python -e . "torch>=2.5,<2.9" "mattersim>=1.1.0"
> .venv-mattersim/bin/mlip-fuzz audit --models mattersim-1m --oracles representation,conservation,dissociation,symmetry,locality --subset fast --out reports/ecosystem_mattersim
>
> uv run mlip-fuzz scorecard \
>   reports/ecosystem_main/audit_*/report.json \
>   reports/ecosystem_mattersim/audit_*/report.json \
>   --out-md reports/ecosystem_scorecard.md
> ```

---

## Citation & License

MIT — see [`LICENSE`](LICENSE). Citation metadata is provided in [`CITATION.cff`](CITATION.cff).
