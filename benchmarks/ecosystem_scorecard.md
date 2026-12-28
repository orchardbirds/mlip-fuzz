# Cross-Ecosystem uMLIP Physical Invariants & Nearsightedness Scorecard

- **Models Audited (8):** mace-mp-small, mace-mpa-0, sevennet-0, chgnet, orb-v3-conservative, orb-v3-conservative-20, orb-v3-direct, mattersim-1m
- **Total Individual Checks:** 958
- **Zero-DFT Oracles:** `representation`, `conservation`, `symmetry`, `dissociation`, `locality`, `differential`

## 1. High-Level Pass/Fail Matrix (Single-Model Physical Oracles)

| Model | Representation | Conservation | Symmetry | Dissociation | Locality | Total FAIL |
|---|---|---|---|---|---|---:|
| `mace-mp-small` | 48/48 PASS | 24/24 PASS | 11/11 PASS | **2 FAIL** (16P/0W) | 3/3 PASS | **2** |
| `mace-mpa-0` | 48/48 PASS | 24/24 PASS | 11/11 PASS | 18/18 PASS | 3/3 PASS | **0** |
| `sevennet-0` | 3 WARN (45P) | 24/24 PASS | 11/11 PASS | **3 FAIL** (15P/0W) | 3/3 PASS | **3** |
| `chgnet` | 48/48 PASS | 24/24 PASS | 11/11 PASS | **5 FAIL** (13P/0W) | 3/3 PASS | **5** |
| `orb-v3-conservative` | **1 FAIL** (39P/8W) | 24/24 PASS | **1 FAIL** (8P/2W) | 3 WARN (15P) | **3 FAIL** (0P/0W) | **5** |
| `orb-v3-conservative-20` | **1 FAIL** (40P/7W) | 2 WARN (22P) | **4 FAIL** (5P/2W) | **3 FAIL** (13P/2W) | **3 FAIL** (0P/0W) | **11** |
| `orb-v3-direct` | **6 FAIL** (36P/6W) | **10 FAIL** (12P/2W) | **3 FAIL** (6P/2W) | **4 FAIL** (14P/0W) | **2 FAIL** (0P/1W) | **25** |
| `mattersim-1m` | 48/48 PASS | 24/24 PASS | 11/11 PASS | **1 FAIL** (17P/0W) | 3/3 PASS | **1** |

## 2. Worst-Case Physical Violation Magnitudes by Model

| Model | Max SE(3)/Cell `|ΔF|` | Max `F` vs FD | Max `σ` vs FD | Far-Field Additivity (`16 Å`) | 60 Å Vacuum Force Leak | `1/N` Repulsion Dilution | Symmetry Erased? |
|---|---:|---:|---:|---:|---:|---:|---|
| `mace-mp-small` | 4.852e-05 eV/A (ok) | 0.002825 eV/A (ok) | 0.004502 GPa (ok) | 9.537e-07 eV (ok) | 9.537e-07 eV/A (ok) | 3.092e-06 frac (ok) | None |
| `mace-mpa-0` | 4.095e-05 eV/A (ok) | 0.003424 eV/A (ok) | 0.01161 GPa (ok) | 1.192e-07 eV (ok) | 9.537e-07 eV/A (ok) | 0 frac (ok) | None |
| `sevennet-0` | 0.009682 eV/A (WARN) | 0.00172 eV/A (ok) | 0.01342 GPa (ok) | 2.861e-06 eV (ok) | 0 eV/A (ok) | 2.897e-07 frac (ok) | None |
| `chgnet` | 0.0001171 eV/A (ok) | 0.002187 eV/A (ok) | 0.01513 GPa (ok) | 1.431e-06 eV (ok) | 9.537e-07 eV/A (ok) | 8.043e-07 frac (ok) | None |
| `orb-v3-conservative` | 0.01177 eV/A (FAIL) | 0.001402 eV/A (ok) | 0.006327 GPa (ok) | 0.00615 eV (WARN) | 0.1473 eV/A (FAIL) | 0.8615 frac (FAIL) | None |
| `orb-v3-conservative-20` | 0.01177 eV/A (FAIL) | 0.001409 eV/A (ok) | 0.3982 GPa (WARN) | 0.038 eV (FAIL) | 0.09133 eV/A (FAIL) | 0.6313 frac (FAIL) | Si_diamond (227 (Fd-3m) -> 166 (R-3m)), TiO2_rutile (136 (P4_2/mnm) -> 7 (Pc)) |
| `orb-v3-direct` | 0.0426 eV/A (FAIL) | 0.1714 eV/A (FAIL) | 6.256 GPa (FAIL) | 0.2201 eV (FAIL) | 0.07506 eV/A (FAIL) | 0.01789 frac (WARN) | TiO2_rutile (136 (P4_2/mnm) -> 102 (P4_2nm)) |
| `mattersim-1m` | 2.015e-05 eV/A (ok) | 0.002946 eV/A (ok) | 0.01396 GPa (ok) | 1.907e-06 eV (ok) | 0 eV/A (ok) | 0 frac (ok) | None |

## 3. All Single-Model Failures & Errors (52)

| Model | Oracle | Structure | Check | Status | Metric | Details |
|---|---|---|---|---|---:|---|
| `mace-mp-small` | dissociation | Si-O | short_range_repulsion | **FAIL** | 3748.9 eV/A | `{"r_cov_sum_A": 1.77, "E_bind_at_0.55A_eV": -303.2746, "phys_min_r_A": 1.5, "phys_min_E_bind_eV": -7.3597}` |
| `mace-mp-small` | dissociation | Cu-O | short_range_repulsion | **FAIL** | 394.35 eV/A | `{"r_cov_sum_A": 1.98, "E_bind_at_0.55A_eV": 75.8375, "phys_min_r_A": 1.786, "phys_min_E_bind_eV": -3.1765}` |
| `sevennet-0` | dissociation | Li-F | short_range_repulsion | **FAIL** | 24.397 eV/A | `{"r_cov_sum_A": 1.85, "E_bind_at_0.55A_eV": 14.2267, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -4.0376}` |
| `sevennet-0` | dissociation | Fe-O | short_range_repulsion | **FAIL** | 188.87 eV/A | `{"r_cov_sum_A": 1.98, "E_bind_at_0.55A_eV": 181.5849, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -3.7028}` |
| `sevennet-0` | dissociation | Cu-O | short_range_repulsion | **FAIL** | 371.75 eV/A | `{"r_cov_sum_A": 1.98, "E_bind_at_0.55A_eV": -8.1464, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -3.6218}` |
| `chgnet` | dissociation | O-O | short_range_repulsion | **FAIL** | 66.879 eV/A | `{"r_cov_sum_A": 1.32, "E_bind_at_0.55A_eV": 11.0283, "phys_min_r_A": 1.211, "phys_min_E_bind_eV": -4.0941}` |
| `chgnet` | dissociation | Si-O | short_range_repulsion | **FAIL** | 93.183 eV/A | `{"r_cov_sum_A": 1.77, "E_bind_at_0.55A_eV": 7.1043, "phys_min_r_A": 1.5, "phys_min_E_bind_eV": -7.1405}` |
| `chgnet` | dissociation | Li-F | short_range_repulsion | **FAIL** | 49.885 eV/A | `{"r_cov_sum_A": 1.85, "E_bind_at_0.55A_eV": 7.4294, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -4.8133}` |
| `chgnet` | dissociation | Fe-O | short_range_repulsion | **FAIL** | 73.79 eV/A | `{"r_cov_sum_A": 1.98, "E_bind_at_0.55A_eV": 5.443, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -5.6166}` |
| `chgnet` | dissociation | Cu-O | short_range_repulsion | **FAIL** | 78.152 eV/A | `{"r_cov_sum_A": 1.98, "E_bind_at_0.55A_eV": 9.029, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -3.5845}` |
| `orb-v3-conservative` | representation | TiO2_rutile_rattled | supercell_2x1x1 | **FAIL** | 0.011771 eV/A | `{"dE_meV_per_atom": 0.63928, "max_dF_eV_per_A": 0.011771, "max_dStress_GPa": 0.108504}` |
| `orb-v3-conservative` | symmetry | SrTiO3_perovskite | wyckoff_zero_force | **FAIL** | 0.0016172 eV/A | `{}` |
| `orb-v3-conservative` | locality | Si-O_2.00A+Cu32@60A | spectator_force_coupling | **FAIL** | 0.14727 eV/A | `{"F0_x_alone": 7.017799, "F0_x_with_spectator": 6.870527, "rel_change_pct": 2.0986, "separation_A": 60.0}` |
| `orb-v3-conservative` | locality | Si-O_2.00A+compressed_Cu32@60A | remote_perturbation_coupling | **FAIL** | 0.0068216 eV/A | `{"F0_x_uncompressed_spec": 6.870527, "F0_x_compressed_spec": 6.877348, "separation_A": 60.0}` |
| `orb-v3-conservative` | locality | Si-O_0.70A+48He@40A | short_range_repulsion_dilution | **FAIL** | 0.86147 frac | `{"F0_x_alone_eV_per_A": -45.4423, "F0_x_with_48_spectators_eV_per_A": -6.2952, "rel_change_pct": 86.15}` |
| `orb-v3-conservative-20` | representation | TiO2_rutile_rattled | supercell_2x1x1 | **FAIL** | 0.011768 eV/A | `{"dE_meV_per_atom": 0.639439, "max_dF_eV_per_A": 0.011768, "max_dStress_GPa": 0.108499}` |
| `orb-v3-conservative-20` | dissociation | H-H | bound_above_dissociation | **FAIL** | 0.28408 eV | `{"spurious_min_r_A": 4.75, "global_phys_min_r_A": 0.739, "global_phys_min_E_bind_eV": -4.5663}` |
| `orb-v3-conservative-20` | dissociation | Si-O | size_consistency_far_field | **FAIL** | 0.019279 eV | `{"E_far": -4.600975, "E_A_plus_E_B": -4.581696, "far_dist_A": 16.0}` |
| `orb-v3-conservative-20` | dissociation | Li-F | size_consistency_far_field | **FAIL** | 0.038001 eV | `{"E_far": -4.244841, "E_A_plus_E_B": -4.282842, "far_dist_A": 16.0}` |
| `orb-v3-conservative-20` | symmetry | Si_diamond | wyckoff_zero_force | **FAIL** | 0.011312 eV/A | `{}` |
| `orb-v3-conservative-20` | symmetry | Si_diamond | relaxation_symmetry_preservation | **FAIL** | 0.020906 frac | `{"sg_before": "227 (Fd-3m)", "sg_after": "166 (R-3m)", "symmetry_erased": true, "converged": true, "n_steps": 6}` |
| `orb-v3-conservative-20` | symmetry | SrTiO3_perovskite | wyckoff_zero_force | **FAIL** | 0.0030767 eV/A | `{}` |
| `orb-v3-conservative-20` | symmetry | TiO2_rutile | relaxation_symmetry_preservation | **FAIL** | 0.0354 frac | `{"sg_before": "136 (P4_2/mnm)", "sg_after": "7 (Pc)", "symmetry_erased": true, "converged": true, "n_steps": 53}` |
| `orb-v3-conservative-20` | locality | Si-O_2.00A+Cu32@60A | spectator_force_coupling | **FAIL** | 0.091331 eV/A | `{"F0_x_alone": 7.45621, "F0_x_with_spectator": 7.364878, "rel_change_pct": 1.2249, "separation_A": 60.0}` |
| `orb-v3-conservative-20` | locality | Si-O_2.00A+compressed_Cu32@60A | remote_perturbation_coupling | **FAIL** | 0.0047126 eV/A | `{"F0_x_uncompressed_spec": 7.364878, "F0_x_compressed_spec": 7.360166, "separation_A": 60.0}` |
| `orb-v3-conservative-20` | locality | Si-O_0.70A+48He@40A | short_range_repulsion_dilution | **FAIL** | 0.63135 frac | `{"F0_x_alone_eV_per_A": -62.1863, "F0_x_with_48_spectators_eV_per_A": -22.9251, "rel_change_pct": 63.13}` |
| `orb-v3-direct` | representation | Si_diamond_rattled | se3_rotation_translation | **FAIL** | 0.016747 eV/A | `{"dE_meV_per_atom": 0.829577, "max_dF_eV_per_A": 0.016747, "max_dStress_GPa": 0.092365}` |
| `orb-v3-direct` | representation | Si_diamond_rattled | o3_mirror_reflection | **FAIL** | 0.010856 eV/A | `{"dE_meV_per_atom": 1.210093, "max_dF_eV_per_A": 0.010856, "max_dStress_GPa": 0.094556}` |
| `orb-v3-direct` | representation | SrTiO3_perovskite_rattled | se3_rotation_translation | **FAIL** | 0.017685 eV/A | `{"dE_meV_per_atom": 0.066562, "max_dF_eV_per_A": 0.017685, "max_dStress_GPa": 0.120322}` |
| `orb-v3-direct` | representation | SrTiO3_perovskite_rattled | o3_mirror_reflection | **FAIL** | 0.012098 eV/A | `{"dE_meV_per_atom": 0.556183, "max_dF_eV_per_A": 0.012098, "max_dStress_GPa": 0.113736}` |
| `orb-v3-direct` | representation | TiO2_rutile_rattled | se3_rotation_translation | **FAIL** | 0.027454 eV/A | `{"dE_meV_per_atom": 1.86239, "max_dF_eV_per_A": 0.027454, "max_dStress_GPa": 0.451275}` |
| `orb-v3-direct` | representation | TiO2_rutile_rattled | o3_mirror_reflection | **FAIL** | 0.042599 eV/A | `{"dE_meV_per_atom": 0.846068, "max_dF_eV_per_A": 0.042599, "max_dStress_GPa": 0.312161}` |
| `orb-v3-direct` | conservation | Cu_fcc_rattled | fd_force_consistency | **FAIL** | 0.17135 eV/A | `{"atom_idx": 1, "axis": 1, "F_model": -1.269046, "F_fd": -1.097696, "h_A": 0.002}` |
| `orb-v3-direct` | conservation | Cu_fcc_rattled | fd_stress_consistency | **FAIL** | 6.2556 GPa | `{"stress_model_GPa": [-9.9284, -13.9716, -11.3179, -5.5231, 1.6181, 0.3964], "stress_fd_GPa": [-15.4128, -20.2272, -17.1606, -6.4551, 2.0921, 0.2548]}` |
| `orb-v3-direct` | conservation | Si_diamond_rattled | fd_force_consistency | **FAIL** | 0.14826 eV/A | `{"atom_idx": 1, "axis": 1, "F_model": -1.454553, "F_fd": -1.306295, "h_A": 0.002}` |
| `orb-v3-direct` | conservation | Si_diamond_rattled | fd_stress_consistency | **FAIL** | 0.72787 GPa | `{"stress_model_GPa": [-6.1967, -6.4583, -4.1966, 2.6283, 3.6628, 0.9781], "stress_fd_GPa": [-6.8781, -7.1038, -4.9245, 2.9245, 3.8205, 1.1553]}` |
| `orb-v3-direct` | conservation | MgO_rocksalt_rattled | fd_force_consistency | **FAIL** | 0.021856 eV/A | `{"atom_idx": 1, "axis": 1, "F_model": 2.563079, "F_fd": 2.584934, "h_A": 0.002}` |
| `orb-v3-direct` | conservation | MgO_rocksalt_rattled | fd_stress_consistency | **FAIL** | 2.9595 GPa | `{"stress_model_GPa": [-10.5296, -15.1512, 1.2677, -6.5662, -1.5633, 4.6955], "stress_fd_GPa": [-12.812, -18.1106, -0.1853, -7.0793, -1.7152, 5.0932]}` |
| `orb-v3-direct` | conservation | SrTiO3_perovskite_rattled | fd_force_consistency | **FAIL** | 0.05356 eV/A | `{"atom_idx": 1, "axis": 1, "F_model": 0.732452, "F_fd": 0.678892, "h_A": 0.002}` |
| `orb-v3-direct` | conservation | SrTiO3_perovskite_rattled | fd_stress_consistency | **FAIL** | 1.5716 GPa | `{"stress_model_GPa": [-40.3144, -26.5011, -19.1074, -5.3701, 0.8565, -5.8144], "stress_fd_GPa": [-41.886, -27.5443, -20.0582, -5.2552, 0.8797, -5.7889]}` |
| `orb-v3-direct` | conservation | TiO2_rutile_rattled | fd_force_consistency | **FAIL** | 0.13189 eV/A | `{"atom_idx": 0, "axis": 1, "F_model": 0.881341, "F_fd": 0.749452, "h_A": 0.002}` |
| `orb-v3-direct` | conservation | TiO2_rutile_rattled | fd_stress_consistency | **FAIL** | 0.90559 GPa | `{"stress_model_GPa": [-40.8537, -38.5989, -70.6743, 9.6299, -5.632, -9.1333], "stress_fd_GPa": [-39.9481, -37.8954, -70.6892, 10.4582, -5.4784, -9.869]}` |
| `orb-v3-direct` | dissociation | Si-O | size_consistency_far_field | **FAIL** | 0.06586 eV | `{"E_far": -4.220158, "E_A_plus_E_B": -4.154298, "far_dist_A": 16.0}` |
| `orb-v3-direct` | dissociation | Li-F | size_consistency_far_field | **FAIL** | 0.22009 eV | `{"E_far": -3.803921, "E_A_plus_E_B": -3.583832, "far_dist_A": 16.0}` |
| `orb-v3-direct` | dissociation | Fe-O | size_consistency_far_field | **FAIL** | 0.029056 eV | `{"E_far": -6.441505, "E_A_plus_E_B": -6.412449, "far_dist_A": 16.0}` |
| `orb-v3-direct` | dissociation | Cu-O | size_consistency_far_field | **FAIL** | 0.060015 eV | `{"E_far": -3.62712, "E_A_plus_E_B": -3.567105, "far_dist_A": 16.0}` |
| `orb-v3-direct` | symmetry | Si_diamond | wyckoff_zero_force | **FAIL** | 0.0020339 eV/A | `{}` |
| `orb-v3-direct` | symmetry | SrTiO3_perovskite | wyckoff_zero_force | **FAIL** | 0.0069391 eV/A | `{}` |
| `orb-v3-direct` | symmetry | TiO2_rutile | relaxation_symmetry_preservation | **FAIL** | 0.032399 frac | `{"sg_before": "136 (P4_2/mnm)", "sg_after": "102 (P4_2nm)", "symmetry_erased": true, "converged": true, "n_steps": 37}` |
| `orb-v3-direct` | locality | Si-O_2.00A+Cu32@60A | spectator_force_coupling | **FAIL** | 0.075058 eV/A | `{"F0_x_alone": 7.395828, "F0_x_with_spectator": 7.320769, "rel_change_pct": 1.0149, "separation_A": 60.0}` |
| `orb-v3-direct` | locality | Si-O_2.00A+compressed_Cu32@60A | remote_perturbation_coupling | **FAIL** | 0.0018954 eV/A | `{"F0_x_uncompressed_spec": 7.320769, "F0_x_compressed_spec": 7.322665, "separation_A": 60.0}` |
| `mattersim-1m` | dissociation | Li-F | short_range_repulsion | **FAIL** | 1.9138 eV/A | `{"r_cov_sum_A": 1.85, "E_bind_at_0.55A_eV": 60.6516, "phys_min_r_A": 1.643, "phys_min_E_bind_eV": -3.697}` |

## 4. Top Cross-Model Differential Force Disagreements

| Model Pair | Structure | Status | Max `|ΔF|` (eV/Å) | RMSE `|ΔF|` (eV/Å) | Max `|Δσ|` (GPa) |
|---|---|---|---:|---:|---:|
| `chgnet vs orb-v3-conservative` | Si_diamond_rattled | FAIL | 0.95359 | 0.42064 | 1.9966 |
| `chgnet vs orb-v3-direct` | Si_diamond_rattled | FAIL | 0.91957 | 0.40513 | 1.7239 |
| `chgnet vs orb-v3-conservative-20` | Si_diamond_rattled | FAIL | 0.91391 | 0.40531 | 2.1768 |
| `sevennet-0 vs chgnet` | TiO2_rutile_rattled | FAIL | 0.82807 | 0.35515 | 1.0605 |
| `mace-mpa-0 vs chgnet` | Si_diamond_rattled | FAIL | 0.71024 | 0.32698 | 2.5686 |
| `mace-mp-small vs sevennet-0` | TiO2_rutile_rattled | FAIL | 0.66961 | 0.29916 | 2.2763 |
| `sevennet-0 vs orb-v3-conservative` | Si_diamond_rattled | FAIL | 0.64248 | 0.2835 | 0.6584 |
| `sevennet-0 vs orb-v3-direct` | Si_diamond_rattled | FAIL | 0.60847 | 0.26307 | 1.2009 |
| `sevennet-0 vs orb-v3-conservative-20` | Si_diamond_rattled | FAIL | 0.60281 | 0.26509 | 0.5675 |
| `mace-mp-small vs orb-v3-conservative` | Si_diamond_rattled | FAIL | 0.59756 | 0.25471 | 1.3177 |
| `mace-mp-small vs orb-v3-direct` | Si_diamond_rattled | FAIL | 0.56354 | 0.23485 | 0.8969 |
| `mace-mp-small vs orb-v3-conservative-20` | Si_diamond_rattled | FAIL | 0.55788 | 0.23742 | 1.4978 |
| `chgnet vs orb-v3-conservative` | TiO2_rutile_rattled | FAIL | 0.53178 | 0.25916 | 0.9423 |
| `chgnet vs orb-v3-conservative-20` | TiO2_rutile_rattled | FAIL | 0.52548 | 0.26242 | 1.111 |
| `mace-mpa-0 vs sevennet-0` | TiO2_rutile_rattled | FAIL | 0.51709 | 0.24103 | 2.7175 |
