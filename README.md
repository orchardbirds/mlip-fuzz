# `mlip-fuzz`

**Deterministic, zero-DFT metamorphic & differential fuzzer for Universal Machine Learning Interatomic Potentials (uMLIPs).**

Static DFT leaderboards (energy/force MAE on near-equilibrium test sets) routinely miss severe physical-law violations hidden in the tails of configurational space—symmetry erasure, non-conservative stresses, short-range repulsive "black holes", `O(3)` parity leaks, `1/N` pair-repulsion dilution, and non-local force coupling across empty vacuum.

`mlip-fuzz` tests **any** `ase.calculators.calculator.Calculator` against **6 zero-DFT physical and cross-model oracles** on a laptop (tested on Apple M3 CPU in under 4 minutes across 8 models) and exports minimal failing `.extxyz` reproducers plus Markdown/JSON scorecards.

---

## Cross-Ecosystem Scorecard (8 Models, 958 Zero-DFT Checks)

Audited on Apple M3 CPU (`seed=42`, `--subset fast`). Full scorecard: [`benchmarks/ecosystem_scorecard.md`](benchmarks/ecosystem_scorecard.md) · Root-cause deep dive: [`benchmarks/orb_v3_locality_investigation.md`](benchmarks/orb_v3_locality_investigation.md) · Downstream catalysis & defect impact: [`benchmarks/downstream_impact.md`](benchmarks/downstream_impact.md).

| Model | Rep. (`SE(3)`/Cell) | Conservation (`F`/`σ`) | Symmetry | Dissociation | Locality (`60 Å` / `1/N`) | Total FAIL |
|---|---|---|---|---|---|---:|
| **`mace-mpa-0`** | 48/48 PASS | 24/24 PASS | 11/11 PASS | 18/18 PASS | 3/3 PASS | **0** |
| **`mattersim-1m`** | 48/48 PASS | 24/24 PASS | 11/11 PASS | **1 FAIL** (17P) | 3/3 PASS | **1** |
| **`mace-mp-small`** | 48/48 PASS | 24/24 PASS | 11/11 PASS | **2 FAIL** (16P) | 3/3 PASS | **2** |
| **`sevennet-0`** | 3 WARN (45P) | 24/24 PASS | 11/11 PASS | **3 FAIL** (15P) | 3/3 PASS | **3** |
| **`chgnet`** | 48/48 PASS | 24/24 PASS | 11/11 PASS | **5 FAIL** (13P) | 3/3 PASS | **5** |
| **`orb-v3-conservative`** | **1 FAIL** (8W) | 24/24 PASS | **1 FAIL** (2W) | 3 WARN (15P) | **3 FAIL** (0P) | **5** |
| **`orb-v3-conservative-20`** | **1 FAIL** (7W) | 2 WARN (22P) | **4 FAIL** (2W) | **3 FAIL** (2W) | **3 FAIL** (0P) | **11** |
| **`orb-v3-direct`** | **6 FAIL** (6W) | **10 FAIL** (2W) | **3 FAIL** (2W) | **4 FAIL** (14P) | **2 FAIL** (1W) | **25** |

### Key Bugs & Architectural Trade-Offs Surfaced Automatically
- **Zero-edge, zero-ZBL non-local force coupling in `orb-v3`:** Because `EnergyHead` mean-pools node latents *before* a nonlinear `SiLU` MLP (`E = N · MLP(mean_i(h_i))`), placing a disconnected `Cu₃₂` cluster **60 Å away** (0 graph edges, `E_ZBL = 0`) shifts the force on a stretched `Si-O` dimer (`2.00 Å`) by **0.147 eV/Å (2.10%)** in `orb-v3-conservative` (`float64`), and compressing that remote cluster shifts `F(Si)` by **6.82 meV/Å** across empty vacuum.
- **`1/N` vanishing ZBL pair repulsion in `orb-v3-conservative-*`:** All five `orb_v3_conservative_*` checkpoints apply `node_aggregation="mean"` to `ZBLBasis` while adding it to total energy, causing supercell non-invariance on `TiO₂` (`1/N` drift) and an **86.1% drop** in close-contact `Si-O` (`0.70 Å`) repulsive force when adding 48 isolated `He` spectators (**9.4× drop** with 198 `He`).
- **Fixed-`k=20` kNN symmetry destruction (`orb-v3-conservative-20`):** Truncating equidistant shells relaxes cubic diamond Si (`227 Fd-3m`) → rhombohedral (`166 R-3m`) and tetragonal rutile `TiO₂` (`136 P4₂/mnm`) → monoclinic (`7 Pc`), and creates a spurious `+0.284 eV` bound pocket on `H-H` at `4.75 Å`.
- **Short-range repulsive "black holes":** `mace-mp-small` (`Si-O`: `-303.3 eV` at `0.55 Å`), `sevennet-0` (`Cu-O`: `-8.15 eV` at `0.55 Å`), and `chgnet` (5/6 dimers). Notably, **`mace-mpa-0`** eliminated these completely (`104/104 PASS`).
- **Downstream catalysis & defect impact ([`benchmarks/downstream_impact.md`](benchmarks/downstream_impact.md)):** On a converged `4×4×5` Cu(111) slab with 16 Å vacuum, `orb-v3-conservative` shifts the intramolecular force on a floating gas-phase CO molecule by **67.89 meV/Å** (getting *worse* as the slab grows from `3×3×4` → `4×4×5`) and causes a **9.5–14.5 meV** mismatch between separated vs. in-box adsorption energy definitions (`mace-mpa-0`: `0.0000 meV`, `0.0000 meV/Å`). On a `4×4×4` Si monovacancy, `orb-v3-*` breaks exact `T_d` nearest-neighbor force symmetry by **3.1–12.8 meV/Å** (`mace-mpa-0`: `0.0000 meV/Å`).
- **`O(3)` mirror-parity leak in `sevennet-0`:** Passes `SE(3)` rotations cleanly, but exhibits up to `9.68 meV/Å` and `0.254 meV/atom` discrepancy under improper mirror reflection (`o3_mirror_reflection`).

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

## Quickstart

Requires Python 3.11–3.12 and [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Install base dependencies + test suite
uv sync --python 3.12 --extra dev

# 2. Self-verify oracles on exact analytical ASE potentials (zero false positives)
uv run pytest -v

# 3. Run a baseline smoke audit
uv run mlip-fuzz audit --models emt --subset emt --oracles representation,conservation,symmetry,locality
```

### Auditing Real uMLIPs

Install optional model extras (`mace`, `orb`, `sevennet`, `chgnet`):

```bash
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

### Auditing Your Own Crystal Corpus (CIF / extxyz)

```bash
uv run mlip-fuzz audit \
  --models mace-mpa-0,orb-v3-conservative \
  --structures path/to/cifs_or_trajectory.extxyz \
  --oracles representation,conservation,symmetry,differential
```

Failing structures are automatically written as minimal `.extxyz` reproducers inside `reports/audit_<timestamp>/reproducers/`.

---

## License

MIT — see [`LICENSE`](LICENSE).
