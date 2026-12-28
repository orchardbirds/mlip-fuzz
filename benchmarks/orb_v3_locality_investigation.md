# Root-Cause Investigation: Supercell Non-Invariance, `1/N` ZBL Dilution, and Non-Local Force Coupling in `orb-v3`

- **Date:** 2026-12-28
- **Hardware:** Apple M3 (16 GB), CPU (`float64` & `float32-high`), zero DFT
- **Package Versions:** `orb-models==0.7.0`, `mace-torch==0.3.17`, `torch==2.8.0`, `ase==3.30.0`
- **Discovered By:** `mlip-fuzz` black-box metamorphic audit (`representation` + `dissociation` oracles)

---

## Executive Summary

Starting from two anomalies flagged automatically by `mlip-fuzz` (`supercell_2x1x1` failure on `TiO₂` and `size_consistency_far_field` failure on `Li-F` at 16 Å), controlled `float64` experiments and source inspection isolated **two distinct, mathematically exact root causes** in `orb-v3`:

1. **`1/N` Vanishing ZBL Pair Repulsion in all five `orb_v3_conservative_*` checkpoints:**
   `orb_models/forcefield/pretrained.py` sets `model.pair_repulsion_fn.node_aggregation = "mean"` for backwards compatibility with all five `orb_v3_conservative_*` checkpoints (`20_omat`, `inf_omat`, `20_mpa`, `inf_mpa`, `omol`), while `ConservativeForcefieldRegressor.forward` adds `pair_repulsion_fn(batch)["energy"]` directly to the *total* energy `interaction_energy`. Consequently, the ZBL repulsive energy and force scale as `1/N`—causing supercell non-invariance on equilibrium crystals and a **9.4× collapse** in close-contact `Si-O` (`0.70 Å`) repulsion when adding 198 disconnected `He` spectators.
2. **Non-Local "Spooky Action at a Distance" Force Coupling via `EnergyHead` (all `orb-v2` & `orb-v3` models):**
   `EnergyHead` (`orb_models/forcefield/models/forcefield_heads.py:L152-158`) computes `E_int = N * MLP(mean_i(h_i))`, applying mean-pooling over node latent vectors *before* a nonlinear `SiLU` MLP. In conservative models, taking the gradient gives `F_j = -∇MLP(mean_k(h_k)) · ∂h_j/∂r_j`, coupling every atom's force to the global system mean `mean_k(h_k)`—even across **60 Å of empty vacuum with 0 graph edges and ZBL = 0**.

---

## Finding 1: Exact `1/N` Supercell Non-Invariance & ZBL Repulsion Dilution

### 1A. `TiO₂` Rutile Supercell Scaling (`orb-v3-conservative`, `float64`)
All supercells have identical local environments (`edges/atom = 93.00`, `max|Δnode_features| < 1.5e-14`), yet `E/atom` and `max|ΔF|` drift strictly as `1/N`:

| Supercell | `N` | `E_head / N` (eV/at) | `E_ZBL_raw` (eV) | `E_ZBL / N` (meV/at) | `|ΔE/N|` vs `1×1×1` | `max |ΔF|` (eV/Å) |
|---|---:|---:|---:|---:|---:|---:|
| `1×1×1` | 6 | `-1.7661202733` | `0.0076745446` | `1.2791` | `0.0000 meV/at` | `0.000000` |
| `2×1×1` | 12 | `-1.7661202733` | `0.0076745446` | `0.6395` | `0.6395 meV/at` | `0.011769` |
| `1×1×2` | 12 | `-1.7661202733` | `0.0076745446` | `0.6395` | `0.6395 meV/at` | `0.011769` |
| `2×2×2` | 48 | `-1.7661202733` | `0.0076745446` | `0.1599` | `1.1192 meV/at` | `0.020595` |
| `2×2×3` | 72 | `-1.7661202733` | `0.0076745446` | `0.1066` | `1.1725 meV/at` | `0.021576` |

### 1B. Close-Contact `Si-O` (`0.70 Å`) Repulsion Diluted by Disconnected `He` Spectators
Placing non-interacting `He` atoms ≥ 30 Å away (0 cross-edges) dilutes `E_ZBL` by `2/N` and collapses the short-range repulsive force on `Si`:

| System (`Si-O @ 0.70 Å` + isolated `He`) | `N_total` | `E_ZBL` (eV) | `F_x(Si)` (eV/Å) |
|---|---:|---:|---:|
| `Si-O` alone | 2 | `5.7914` | `-45.4423` |
| `Si-O` + 8 `He` | 10 | `1.1583` | `-12.7119` |
| `Si-O` + 48 `He` | 50 | `0.2317` | `-6.2951` |
| `Si-O` + 198 `He` | 200 | `0.0579` | `-4.8423` |

**Implication:** In large MD cells (100–10,000 atoms), the ZBL repulsive wall intended to prevent atomic fusion in `orb-v3-conservative-*` becomes effectively negligible (`∝ 1/N`).

---

## Finding 2: Zero-Edge, Zero-ZBL Non-Local Force Coupling Across 60 Å of Vacuum

### 2A. Far-Field Energy Size-Inconsistency (`Li-F`, `pbc=False`, `float64`)
For `Li` and `F` separated by `d ∈ [6.5, 80.0] Å` (`n_edge = 0`), the additivity error `E(Li+F) - (E(Li) + E(F))` is constant and distance-independent:
- **`orb-v3-conservative`:** `+6.1507 meV` at 6.5 Å, 16 Å, and 80 Å.
- **`orb-v3-direct`:** `-220.0874 meV` at 6.5 Å, 16 Å, and 80 Å.

### 2B. Instantaneous Force Coupling Across 60 Å of Empty Vacuum (`ZBL === 0.0`)
Target: stretched `Si-O` dimer at `r = 2.00 Å` (`> r_cov(Si) + r_cov(O) = 1.77 Å`, verified `E_ZBL = 0.0`).
Spectators placed **60 Å away** (`cross_edges = 0`), evaluated in `float64`:

| Configuration | Cross-Edges | `orb-v3-conservative` `F_x(Si)` | `|ΔF|` (`%`) | `mace-mp-small` Control `|ΔF|` |
|---|---:|---:|---:|---:|
| `Si-O` alone (`N=2`) | — | `+7.017800 eV/Å` | `0.000000` (`0.00%`) | `0.000000` (`0.00%`) |
| `Si-O` + `Cu₃₂` @ 60 Å (`N=34`) | `0` | `+6.870526 eV/Å` | **`0.147275 eV/Å` (`2.10%`)** | `0.000000` (`0.00%`) |
| `Si-O` + `Cu₃₂` (10% compressed) @ 60 Å (`N=34`) | `0` | `+6.877348 eV/Å` | **`0.140453 eV/Å` (`2.00%`)** | `0.000000` (`0.00%`) |
| `Si-O` + `32 × F` @ 60 Å (`N=34`) | `0` | `+6.824576 eV/Å` | **`0.193226 eV/Å` (`2.75%`)** | `0.000000` (`0.00%`) |

Notably, **compressing the disconnected `Cu₃₂` cluster 60 Å away** (constant `N = 34`, constant stoichiometry, 0 cross-edges) instantaneously shifts `F_x(Si)` by **`6.82 meV/Å`**—demonstrating a non-zero cross-Hessian `∂²E / ∂r_A ∂r_B ≠ 0` across empty vacuum.

**Note on newer Orbital models:** `ChargeConditionedEnergyHead` (`forcefield_heads.py:L611-696`, used in newer `orbmol` models) explicitly fixes this by applying the MLP per-atom before sum-pooling (`sum_i(MLP(h_i))`), whereas `EnergyHead` (used across `orb-v2` and all `orb-v3` inorganic models) retains mean-pooling before the nonlinear MLP.

---

## Reproducing via `mlip-fuzz`

This finding has been codified as Oracle #6 (`locality`) in `mlip-fuzz`:

```bash
mlip-fuzz audit --models mace-mp-small,orb-v3-conservative,orb-v3-direct --oracles locality
```
