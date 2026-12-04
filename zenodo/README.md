# Dutch forest forecasting challenge pilot: input tables

Input tables of the **Netherlands pilot** of a forest forecasting challenge based on National Forest Inventory (NFI) data. Modelling groups initialise process-based forest models (e.g. iLand, ForClim) with the sixth and seventh Dutch National Forest Inventory (Nederlandse Bosinventarisatie: **NBI6**, 2012–2013, and **NBI7**, 2017–2021) and predict the forest state at **NBI8**, before NBI8 is released (expected by end of April 2027). This makes the challenge a true out-of-sample validation.

The tables are built from public sources by the code at <https://github.com/future-forests/forecast-challenge>.

## Files

| File | Rows | Content |
|------|-----:|---------|
| `nbi_forecast.csv` | 21,030 | inventory: one row per plot × survey × species (3,442 plots, 63 species) |
| `nbi_environment.csv` | 3,442 | static terrain and soil forcings: one row per plot |
| `nbi_climate.csv` | 1,938,398 | monthly climate: one row per plot × month, January 1979 – October 2026 (3,377 plots) |
| `LICENSE` | | Creative Commons Attribution 4.0 International (CC BY 4.0) |

The tables join on `plot_id`. Files are comma-separated, UTF-8, with a header row; missing values are empty cells.

## Plot locations

Exact plot locations are confidential and are not part of this dataset. Each plot is located only by its cell of the **INSPIRE 1 km × 1 km grid** (ETRS89-LAEA, EPSG:3035), column `inspire_1km_cell` in `nbi_environment.csv`. The INSPIRE Directive (2007/2/EC) defines this grid, and EU-Forest (Mauri et al. 2017) used it to publish NFI plots, including Dutch ones. No forcing is computed at the exact plot location: terrain and soil are means over the 1 km cell, and the climate comes from the 0.1° cell that holds the centre of the 1 km cell. Plots in the same cell therefore have identical forcings.

65 plot ids have no known location: their forcings in `nbi_environment.csv` are empty, and they have no rows in `nbi_climate.csv`.

## nbi_forecast.csv

A long table with one row per **plot × survey × species**. Each plot × species has at most two rows (NBI6, NBI7). A species absent from a survey has no row for that survey (no explicit zero rows). Plot-level values are repeated on each species row.

| Column | Unit | Surveys | Definition |
|--------|------|---------|------------|
| `plot_id` | | both | NBI plot number (same id in NBI6 and NBI7) |
| `survey` | | both | `NBI6` or `NBI7` |
| `year` | | both | year of the survey date |
| `permanent` | | both | plot remeasured at the same location with trees re-identified (NBI table `data_permanent_NBI6_NBI7`) |
| `species_code` | | both | NBI species code (NBI table `lookup_NBI7_Boomsoort`) |
| `plot_area_ha` | ha | both | forested area of the plot circle |
| `n_stems_patch` | stems per 0.1257 ha | both | living stems on the reference patch (see below) |
| `dbh_min_cm`, `dbh_mean_cm`, `dbh_max_cm` | cm | both | DBH of living stems; mean over the patch stems |
| `basal_area_m2_ha` | m²/ha | both | basal area of living stems |
| `volume_growth_m3_ha_yr` | m³/ha/yr | both | official plot volume increment (NBI6 `Bijgroei_volume_m3_ha_jaar`, NBI7 `volume_growth_m3_ha_yr`) |
| `dbh_growth_min_cm`, `_mean_cm`, `_max_cm` | cm over the interval | NBI7 | survivors: DBH(NBI7) − DBH(NBI6) |
| `recruitment_stems_ha` | stems/ha over the interval | NBI7 | new trees ≥ 5 cm inside the smaller of the two circles |
| `harvest_stems_patch` | stems per 0.1257 ha | NBI7 | NBI6-living trees harvested by NBI7 (fate codes 1, 11) |
| `mortality_stems_patch` | stems per 0.1257 ha | NBI7 | NBI6-living trees dead by NBI7: removed (fate codes 2, 3, 8, 9) or standing dead (NBI7 tree class 5). Broken stem (6), lying stem (7) and lying pieces (8) are not counted |

**Living trees:** NBI6 tree class 1–3, NBI7 class 1–4 (class 4 is "dead" in NBI6 but "suppressed" in NBI7), DBH ≥ 5 cm.

**Dynamic variables** (the last four groups) are computed only on NBI7 rows of permanent plots. They are **NA, never 0, on all NBI6 rows** and on non-permanent plots, where trees cannot be re-identified.

**Plot-size standardisation.** NBI tree plots are circles of 5–20 m radius, chosen in the field so that about 20 trees ≥ 5 cm fall inside. At stand edges only the forested part counts. Raw counts per plot are therefore not comparable. Every plot is put on one reference patch of **0.1257 ha** (the 20 m circle). Each tallied tree becomes `round(stems_per_ha × 0.1257)` identical copies, where `stems_per_ha` = 10,000 / plot area in m². Rounding uses the largest-remainder method within each plot × species, so the plot totals stay unbiased at every radius: the table reproduces the official plot basal area with median ratio 1.000. Harvest and mortality use the tree's NBI6 weight.

**Recruitment** uses only new trees inside the smaller of the NBI6 and NBI7 circles, divided by that circle's area × the NBI7 forest share. This way a circle that grew does not turn existing trees into recruits. Ingrowth is not back-modelled.

Why plots, rows and values are missing (not measured, not revisited, not forest, replacement plot ids, non-permanent plots) is explained in [`missing_data/README.md`](https://github.com/future-forests/forecast-challenge/blob/main/missing_data/README.md) of the code repository.

## nbi_environment.csv

Static forcings: **one row per plot**, for every `plot_id` of `nbi_forecast.csv`. Every forcing is a mean over the INSPIRE 1 km cell that holds the plot.

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number |
| `location_plot_id` | | | plot whose location was used: `plot_id` itself, or for an NBI6 plot id without NBI7 coordinates its NBI7 replacement plot (id ≥ 91000), set up at the same location. Empty when no location is known: all forcings are then empty |
| `inspire_1km_cell` | | INSPIRE grid | 1 km cell holding the plot, EEA reference grid code `1km E<x> N<y>` written without spaces, e.g. `1kmE3960N3200`: lower-left corner in km, ETRS89-LAEA (EPSG:3035) |
| `elevation_m` | m | ASTER GDEM v3 | mean elevation over the 1 km cell, 1 m |
| `slope_deg` | ° | ASTER GDEM v3 | mean over the 1 km cell of the Horn (1981) 3 × 3 slope (30 m spacing), 0.1° |
| `soil_wrb_group` | | SoilGrids 2.0 | most frequent most-probable WRB (2006) reference soil group in the 1 km cell |
| `clay_<d>_pct`, `silt_<d>_pct`, `sand_<d>_pct` | % | SoilGrids 2.0 | mean prediction, fine earth fraction (< 2 mm), mean over the 1 km cell, 0.1 % |
| `ph_h2o_<d>` | pH | SoilGrids 2.0 | mean prediction, pH in water, mean over the 1 km cell, 0.1 |

`<d>` is one of the six SoilGrids depths: `0_5cm`, `5_15cm`, `15_30cm`, `30_60cm`, `60_100cm`, `100_200cm`.

**Cell means.** Terrain is the mean over 33 × 33 points about 30 m apart in the 1 km cell (bilinear elevation; Horn slope with neighbours 30 m away along true north and east; ASTER voids skipped). Soil is the mean over 20 × 20 points 50 m apart, each taking the 250 m SoilGrids cell it falls in; points without data (water, built-up area) are skipped, and the WRB group is the most frequent class. 3,377 located plots lie in 3,242 cells. For 5 located plots, no point of the 1 km cell has SoilGrids texture or pH data: these columns are empty, while `soil_wrb_group` is given. Aspect is not provided: the aspect of a 1 km cell in the Netherlands carries almost no information.

## nbi_climate.csv

Monthly climate: **one row per plot × year × month**, January 1979 – October 2026, for every plot with a known location.

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number |
| `year`, `month` | | | calendar month |
| `n_days` | days | | days of the month with AgERA5 data |
| `complete_month` | | | `True` when `n_days` equals the number of days in the month |
| `temp_mean_c` | °C | AgERA5 | mean of the daily mean air temperature at 2 m |
| `temp_max_mean_c` | °C | AgERA5 | mean of the daily maximum air temperature at 2 m |
| `temp_min_mean_c` | °C | AgERA5 | mean of the daily minimum air temperature at 2 m |
| `precip_sum_mm` | mm | AgERA5 | monthly total precipitation |
| `rel_humidity_mean_pct` | % | AgERA5, derived | mean daily relative humidity, 100 · e_a / e_s, at most 100 |
| `vpd_mean_kpa` | kPa | AgERA5, derived | mean daily vapour pressure deficit, e_s − e_a, at least 0 |
| `cloud_cover_mean_pct` | % | AgERA5 | mean daily total cloud cover |
| `solar_radiation_sum_mj_m2` | MJ/m² | AgERA5 | monthly total downward shortwave radiation at the surface |
| `longwave_radiation_sum_mj_m2` | MJ/m² | ERA5-Land | monthly total downward longwave radiation at the surface |
| `wind_speed_mean_m_s` | m/s | AgERA5 | mean daily wind speed at 10 m |
| `pet_sum_mm` | mm | AgERA5 | monthly total FAO-56 Penman-Monteith reference evapotranspiration |
| `cmi_sum_mm` | mm | AgERA5, derived | climate moisture index, `precip_sum_mm` − `pet_sum_mm` |
| `surface_pressure_mean_kpa` | kPa | ERA5-Land | monthly mean surface air pressure |

**Monthly values.** Fluxes are summed over the days of the month (precipitation, radiation, evapotranspiration, climate moisture index). State variables are averaged (temperature, humidity, vapour pressure deficit, cloud cover, wind, pressure). Monthly maximum and minimum temperature are the means of the daily maxima and minima. AgERA5 monthly values are computed from daily values (AgERA5 days are local-time days). Pressure and longwave radiation come from the ERA5-Land monthly means (UTC). Longwave radiation is the monthly mean of the daily 00:00 → 24:00 UTC total, multiplied by `n_days`, taken from the by-hour-of-day product because the monthly averaged product is wrong for accumulated variables from September 2022 to February 2024 ([ECMWF known issue](https://forum.ecmwf.int/t/issue-affecting-era5-land-monthly-averaged-reanalysis-for-the-period-september-2022-to-february-2024/2370)). Values are rounded to 2 decimals.

**Completeness.** All months in this version are complete (`complete_month` is `True` everywhere). The ERA5-Land values of October 2026 are preliminary and may be revised in a later version.

**Cells.** AgERA5 and ERA5-Land share one grid of 0.1° cells (about 11 km north–south × 7 km east–west). Each plot takes the cell that holds the centre of its INSPIRE 1 km cell: 3,377 plots lie in 442 cells. ERA5-Land has no data for 33 of these cells, on the coast and the Wadden Islands; their 93 plots take pressure and longwave radiation from the nearest ERA5-Land point with data, up to 29 km away.

**Derived variables** follow FAO-56 (Allen et al. 1998, eq. 11–12). They use AgERA5's daily mean vapour pressure e_a and the saturation vapour pressure e_s = [e°(T_max) + e°(T_min)] / 2, with e°(T) = 0.6108 · exp(17.27 T / (T + 237.3)) kPa. Relative humidity and vapour pressure deficit are computed per day, then averaged.

The values are exact AgERA5 and ERA5-Land values, with no noise added.

## Licence and terms of use

The tables are licensed under **CC BY 4.0** (see `LICENSE`). Please cite this dataset, [doi:10.5281/zenodo.24827624](https://doi.org/10.5281/zenodo.24827624) (the record page gives the full citation), together with the sources below. The terms of the sources also apply:

- **NBI6 and NBI7** (Stichting Probos, public NBI databases, NBI7 version of July 2024): any publication using these data must include an acknowledgement to the Dutch Ministry of Agriculture, Fisheries, Food Security and Nature (LVVN) and cite the main report: Schelhaas et al. (2022), *Zevende Nederlandse Bosinventarisatie*, WOt-rapport 142.
- **AgERA5 v2.0:** Boogaard et al. (2020), *Agrometeorological indicators from 1979 to present derived from reanalysis*, Copernicus Climate Change Service (C3S) Climate Data Store, doi:10.24381/cds.6c68c9bb.
- **ERA5-Land:** Muñoz Sabater (2019), *ERA5-Land monthly averaged data from 1950 to present*, C3S Climate Data Store, doi:10.24381/cds.68d2bb30.
  Contains modified Copernicus Climate Change Service information (2026). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- **ASTER GDEM v3:** NASA/METI/AIST/Japan Spacesystems and U.S./Japan ASTER Science Team (2019), *ASTER Global Digital Elevation Model V003*, doi:10.5067/ASTER/ASTGTM.003.
- **SoilGrids 2.0:** Poggio et al. (2021), *SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty*, SOIL 7, 217–240, doi:10.5194/soil-7-217-2021.
- **INSPIRE grid:** Directive 2007/2/EC (INSPIRE). Mauri, Strona & San-Miguel-Ayanz (2017), *EU-Forest, a high-resolution tree occurrence dataset for Europe*, Scientific Data 4, 160123, doi:10.1038/sdata.2016.123.
- **FAO-56:** Allen et al. (1998), *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56.
