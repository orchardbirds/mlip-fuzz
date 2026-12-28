# Downstream Workflow Impact: Catalysis & Point Defects

- **Date:** 2026-12-28
- **Hardware:** Apple M3 (16 GB), CPU (`float64` for MACE & Orb v3; native `float32` for MatterSim-1M)
- **Script:** [`scripts/downstream_impact.py`](../scripts/downstream_impact.py)
- **Raw Data:** [`benchmarks/downstream_impact.json`](downstream_impact.json)

---

## Why This Matters
Abstract fuzzing failures (like non-local `EnergyHead` mean-pooling or `1/N` ZBL dilution) only matter if they corrupt real materials-science calculations. Here we test two textbook workflows—**heterogeneous catalysis adsorption energies** and **semiconductor point-defect formation energies**—across `mace-mpa-0`, `mattersim-1m`, `orb-v3-conservative`, and `orb-v3-direct`.

---

## Workflow A: CO Adsorption on Cu(111) (`E_ads` Reference Paradox & Vacuum-CO Force Shift)

Catalysis workflows compute adsorption energy using either:
1. **Separated reference:** `E_ads_sep = E(slab + CO_bound) - E(slab) - E(CO_gas)`
2. **In-box vacuum reference:** `E_ads_far = E(slab + CO_bound) - E(slab + CO @ 16 Å in vacuum)`

For any size-consistent short-range potential (`r_cut <= 6 Å`), once the lateral slab cell exceeds `r_cut` (`3×3×4`: `7.67 Å`, `4×4×5`: `10.22 Å`, with `16 Å` vertical clearance), `ΔE_ref = E_far - (E_slab + E_CO)` and the intramolecular force shift on the floating CO molecule (`r_CO = 1.20 Å`) **must both be identically zero**.

| Model | Slab (`N_Cu`) | `E_ads_sep` (eV) | `E_ads_far` (eV) | `ΔE_ref` Discrepancy | Vacuum-CO Force Error (`16 Å` above slab vs. gas) |
|---|---|---:|---:|---:|---:|
| **`mace-mpa-0`** (`fp64`) | `3×3×4` (36) | `-0.5932` | `-0.5932` | **`0.0000 meV`** | **`0.0000 meV/Å`** |
| **`mace-mpa-0`** (`fp64`) | `4×4×5` (80) | `-0.5989` | `-0.5989` | **`0.0000 meV`** | **`0.0000 meV/Å`** |
| **`mattersim-1m`** (`fp32`) | `3×3×4` (36) | `-0.5438` | `-0.5438` | **`-0.0057 meV`** | **`0.0916 meV/Å`** |
| **`mattersim-1m`** (`fp32`) | `4×4×5` (80) | `-0.5441` | `-0.5441` | **`-0.0057 meV`** | **`0.0491 meV/Å`** |
| **`orb-v3-conservative`** (`fp64`) | `3×3×4` (36) | `-1.1428` | `-1.1573` | **`+14.53 meV`** | **`56.46 meV/Å`** |
| **`orb-v3-conservative`** (`fp64`) | `4×4×5` (80) | `-1.1704` | `-1.1799` | **`+9.45 meV`** | **`67.89 meV/Å`** |
| **`orb-v3-direct`** (`fp64`) | `3×3×4` (36) | `-0.8250` | `-0.8221` | **`-2.91 meV`** | **`4.22 meV/Å`** |
| **`orb-v3-direct`** (`fp64`) | `4×4×5` (80) | `-0.7938` | `-0.7880` | **`-5.74 meV`** | **`4.14 meV/Å`** |

*(Note: On the small `2×2×3` slab, lateral width is `5.11 Å < 6.0 Å`, so floating CO interacts legitimately with its periodic image in `6 Å`-cutoff models; `3×3×4` and `4×4×5` eliminate all periodic CO–CO edges.)*

### Key Takeaway
In **`orb-v3-conservative`**, the intramolecular force on a gas-phase CO molecule floating 16 Å in empty vacuum above Cu(111) shifts by **`56.5–67.9 meV/Å`**, **and the error grows worse as the slab gets larger (`3×3×4` → `4×4×5`)**! That is an exact consequence of `EnergyHead`'s mean-pooled MLP (`E = N · MLP(mean_i(h_i))`): adding more Cu atoms pushes the global mean latent $\bar{\mathbf{h}}$ further away from isolated CO, shifting $\nabla_{\bar{\mathbf{h}}}\text{MLP}(\bar{\mathbf{h}})$—meaning larger slabs actually increase the non-local bias on desorbed molecules, equilibrium bond lengths, and vibrational frequencies. Meanwhile, `E_ads_sep` and `E_ads_far` disagree by **`9.5–14.5 meV`** purely from the choice of separated vs. in-box reference.

---

## Workflow B: Neutral Monovacancy in Diamond Si (`2×2×2` → `4×4×4`)

We compute the unrelaxed neutral vacancy formation energy `E_vac = E(N-1) - ((N-1)/N) E(N)` and the forces on the 4 symmetry-equivalent (`T_d`) nearest neighbors surrounding the vacancy across `2×2×2` (`N=64, L=10.86 Å`), `3×3×3` (`N=216, L=16.29 Å`), and `4×4×4` (`N=512, L=21.72 Å`):

| Model | `E_vac` `2×2×2` (eV) | `E_vac` `3×3×3` (eV) | `E_vac` `4×4×4` (eV) | `|ΔE_vac|` (`3×3×3` → `4×4×4`) | `T_d` NN Force Anisotropy (`max - mean`, `4×4×4`) |
|---|---:|---:|---:|---:|---:|
| **`mace-mpa-0`** (`fp64`) | `2.845602` | `2.848333` | `2.848332` | **`0.001 meV`** | **`0.0000 meV/Å`** |
| **`mattersim-1m`** (`fp32`) | `2.879850` | `2.880819` | `2.876448` | `4.37 meV` *(fp32 sum)* | **`0.0020 meV/Å`** |
| **`orb-v3-conservative`** (`fp64`) | `3.624167` | `3.619309` | `3.619825` | **`0.516 meV`** | **`3.141 meV/Å`** |
| **`orb-v3-direct`** (`fp64`) | `3.448393` | `3.465483` | `3.463748` | **`1.735 meV`** | **`12.796 meV/Å`** |

### Key Takeaway
- **`mace-mpa-0`** converges cleanly to **`0.001 meV`** between `3×3×3` and `4×4×4` (once `L > 2 × 6 Å = 12 Å`) and preserves exact `T_d` force symmetry (`0.0000 meV/Å` spread across all 4 vacancy neighbors).
- **`orb-v3-conservative`** and **`orb-v3-direct`** break the exact `T_d` symmetry of the 4 equivalent vacancy neighbors by **`3.14 meV/Å`** and **`12.80 meV/Å`** respectively, and still exhibit `0.52–1.74 meV` `E_vac` drift from `3×3×3` → `4×4×4` (reflecting both the 5-hop receptive field and `EnergyHead` mean-pooling).
- Beyond invariance, cross-model disagreement on the *same* unrelaxed Si vacancy is striking: `mace-mpa-0` (`2.85 eV`) and `mattersim-1m` (`2.88 eV`) agree closely, whereas `orb-v3-*` predicts `3.46–3.62 eV` (+0.6–0.8 eV higher).
