# Missing data in the NBI6 + NBI7 forecast table

This folder explains why some plots, rows and values are missing from the inventory table `nbi_forecast.csv`. The files are made by [`dev/missing_data_report.py`](../dev/missing_data_report.py), which also prints every number below (run it from `dev/` after `nbi_to_forecast_table.py`).

| File | Content |
|------|---------|
| [`non_missing_per_column.png`](non_missing_per_column.png) | Non-missing values per output column, split by survey |
| [`plot_status_per_survey.png`](plot_status_per_survey.png) | Why each plot id is (or is not) in the table, per survey |
| [`plot_status.csv`](plot_status.csv) | One row per plot id (NBI6 ∪ NBI7, ids as in the table, see §2): status in NBI6 and in NBI7 (no coordinates) |

Numbers below refer to the table built on 2026-12-14.

## 1. Plot level: why a plot has no rows

There are 3,869 plot ids across both surveys. A plot is in the table only if NBI7 surveyed it (§2). It then has rows for a survey only if that survey measured at least one living tree (NBI6 class 1–3, NBI7 class 1–4; DBH ≥ 5 cm) inside the plot circle, or, in NBI7 on a permanent plot, if trees living in NBI6 were harvested or died (rows with 0 stems, see §3).

| Status | NBI6 | NBI7 | Reason |
|--------|-----:|-----:|--------|
| in table | 2,854 | 3,090 | measured, ≥ 1 living tree |
| in table, no living tree (harvest or mortality only) | 0 | 26 | permanent plot whose NBI6 trees were all harvested or died (e.g. clear-cut): only rows with 0 stems |
| living trees, dropped: not surveyed in NBI7 | 209 | 0 | NBI6 measured living trees, but NBI7 did not survey the plot, so its NBI7 state is unknown: its NBI6 rows are dropped (see §2) |
| plot not in survey | 189 | 265 | the plot id is absent from that survey's plot table (see §2) |
| 92 no permission | 86 | 183 | not measured: owner refused access |
| 93 inaccessible | 114 | 152 | not measured: point unreachable |
| 94 not visited | 5 | 4 | not measured |
| 91 not forest | 121 | 66 | point is not forest at that survey |
| 95 deforested | 49 | 20 | forest removed (land-use change) |
| 96 not in selection | 133 | 3 | outside the forest map used to select points |
| forest, no tree records | 78 | 52 | forest but no tallied trees (e.g. young stand, all trees < 5 cm) |
| trees, none living ≥ 5 cm in circle | 31 | 8 | only dead, lying, removed or out-of-circle trees |

Codes 91–96 are the NBI stand-form codes (`verschijningsvorm` / `stand_form`, `lookup_NBI7_Verschijningsvorm`). For codes 91–96 the NBI7 database replaces all measurement fields with N/A (NBI7 README, errata July 2024). The survey date is also missing for 133 NBI6 and 102 NBI7 plots, all of them not visited.

Status changes between surveys are real and informative. For example, 17 plots with NBI6 rows were deforested (95) by NBI7. See the cross-table in `plot_status.csv`.

## 2. Which plots are in the table

- **Plot ids are NBI7 ids.** When an earlier point could not be found, NBI7 crews set up a new permanent point at the same coordinates with an id ≥ 91000 (NBI7 field instruction: Daamen, Clerkx & Schelhaas, WOt-technical report 151). The old id is stored in `plot_number_old` (67 replacement plots). The NBI6 data of the old id take the replacement id, in the table and in `plot_status.csv`: 53 replacement plots have NBI6 rows, 52 of them also NBI7 rows. Trees cannot be rematched across the two ids, so these plots are not permanent.
- **Renumbered 90xxx plots (92):** renumbered before NBI6, they keep the same id in both surveys and need no action; 81 of them are permanent.
- **Plots that NBI7 did not survey are dropped (209).** Their NBI7 state is unknown, so their NBI6 rows cannot help to forecast NBI8: 65 are absent from the NBI7 plot table (and have no known location), 107 had no permission (92), 33 were inaccessible (93) and 4 were not visited (94). Stand form 96 (not in selection) would be dropped too, but no plot with NBI6 rows has it in NBI7.
- **Plots with NBI6 rows only (65) are kept.** NBI7 surveyed them and found no living tree ≥ 5 cm in the circle: 17 deforested (95), 14 not forest (91), 29 forest without tree records, 5 with only dead, removed or out-of-circle trees.
- The remaining one-survey plot ids reflect changes in the sample: points that became forest, or left the forest map, between surveys.

## 3. Row level: why dynamic variables are NA

| Columns | NA when | Why |
|---------|---------|-----|
| `dbh_growth_*`, `recruitment_stems_ha`, `harvest_stems_ha`, `mortality_stems_ha` | every NBI6 row | no earlier survey in this dataset (by design: NA, never 0) |
| same | NBI7 rows on non-permanent plots | in NBI6, temporary plots were not marked, so individual trees cannot be re-identified (NBI7 field instruction). Only the 1,413 permanent plots (NBI table `data_permanent_NBI6_NBI7`, column `permanent`) support tree-level dynamics |
| `dbh_growth_*` | 1,243 of 5,134 NBI7 rows on permanent plots | the species has no surviving tree (alive in both surveys): only recruits, or a row with 0 stems |
| `recruitment_stems_ha` | 70 NBI7 rows on permanent plots | rows with 0 stems on the 26 plots whose NBI7 forest area is 0 (e.g. clear-cut): no area to count recruits on |

**Rows with 0 stems:** 318 NBI7 rows on 227 permanent plots have `n_stems_ha` = 0: the species lost all its living trees to harvest or mortality between NBI6 and NBI7. These rows hold that species' harvest and mortality; basal area and volume growth are 0, DBH and DBH growth are NA. Every other row has living stems.

Of the 1,413 permanent plots, 1,381 are in the table for both surveys. Of the other 32, 29 had no living tree in NBI6 (e.g. a young stand) and 11 had in NBI7 neither living trees nor trees harvested or dead since NBI6; 8 of them are in neither survey.

## 4. Value level

| Column | Missing | Why |
|--------|--------:|-----|
| `plot_area_ha`, `volume_growth_m3_ha_yr` | 3 NBI7 rows (plots 44932, 59631, 83396) | stand form 95 (deforested): area set to N/A in the NBI7 database although living trees were tallied |

## 5. Tree level: records not used

| | NBI6 | NBI7 | Why |
|--|-----:|-----:|-----|
| tree records | 79,880 | 78,370 | |
| class 0 "removed" (no DBH) | 6,800 | 5,615 | tree gone since the previous survey; NBI7 fate in `harvest_status` |
| dead / lying classes | 4,711 + 33 + 4 + 4,266 + 590 | 5,162 + 995 + 4,705 + 1,305 | NBI6: 4–8; NBI7: 5–8 |
| living ≥ 5 cm but outside the current circle (`stems_per_ha` = 0) | 1,598 | 1,935 | the radius shrank; the tree is kept for rematch only |

## 6. Data source mix-up (fixed)

Before 2026-11-25, the NBI6 tree input of the code (`dev/data/NBI6_boomgegevens.csv`) held the **MFV** (2001–2005) tree table, not NBI6: 99.997% of rows match `data_MFV_boomgegevens` in the Access database. As a result, earlier "NBI6 → NBI7" growth and recruitment were actually MFV → NBI7. `dev/data/NBI6_boomgegevens.csv` is now exported from `data_NBI6_boomgegevens` (`mdb-export`).
