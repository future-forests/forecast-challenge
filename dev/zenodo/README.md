# Dutch forest forecasting challenge pilot: input tables

Input tables of the **Netherlands pilot** of the Future Forests Forecast Challenge, based on National Forest Inventory (NFI) data. Modelling groups initialise forest growth models with the Dutch National Forest Inventory (Nederlandse Bosinventarisatie: **NBI6**, 2012–2013, and **NBI7**, 2017–2021) and predict the forest state at **NBI8**, expected by end of April 2027.

The tables are built from public sources by the code at <https://github.com/future-forests/forecast-challenge>.

## Files

| File | Rows | Content |
|------|-----:|---------|
| `nbi_forecast.csv` | 20,681 | inventory: one row per plot × survey × species (3,181 plots: 3,116 with NBI7 rows, 65 with NBI6 rows only; 63 species) |
| `nbi_environment.csv` | 3,181 | static terrain and soil forcings: one row per plot |
| `nbi_climate.csv` | 1,829,075 | monthly climate: one row per plot × month, January 1979 – November 2026 (3,181 plots) |
| `species_codes.csv` | 63 | NBI species codes with scientific name, Dutch name and type (`conifer` or `broadleaf`) |
| `LICENSE` | | Creative Commons Attribution 4.0 International (CC BY 4.0) |

The tables join on `plot_id`. Files are comma-separated, UTF-8; missing values are empty cells.

**Plot locations are confidential.** Plots are located only by their cell of the INSPIRE 1 km × 1 km grid (ETRS89-LAEA, EPSG:3035; `inspire_1km_cell` in `nbi_environment.csv`). All forcings are computed for that cell, never at the exact plot location, so plots in the same cell share their forcings. Every plot has a known location.

## nbi_forecast.csv

The table holds the plots whose NBI7 state is known: the 3,116 plots with NBI7 rows, which are the plots to forecast, and 65 plots with NBI6 rows only, which NBI7 surveyed and found deforested, not forest or without living trees ≥ 5 cm. Plots that NBI7 did not survey (no permission, inaccessible, not visited, or no longer in the sample) are left out.

One row per **plot × survey × species** with living trees; a species absent from a survey has no row for that survey, with one exception: on permanent plots, a species whose NBI6 trees were all harvested or died by NBI7 has an NBI7 row with 0 stems, which holds its harvest and mortality (318 rows, see below). `year`, `permanent` and `plot_area_ha` describe the plot and are repeated on each of its species rows; all other values are per species.

| Column | Unit | Surveys | Definition |
|--------|------|---------|------------|
| `plot_id` | | both | NBI7 plot number, also on NBI6 rows: where NBI7 set up a replacement plot (id ≥ 91000) at the location of an NBI6 plot it could not find, the NBI6 rows carry the replacement id; such plots are not permanent |
| `survey` | | both | `NBI6` or `NBI7` |
| `year` | | both | year of the survey date |
| `permanent` | | both | plot remeasured at the same location with trees re-identified |
| `species_code` | | both | NBI species code (NBI table `lookup_NBI7_Boomsoort`), listed in `species_codes.csv` |
| `plot_area_ha` | ha | both | forested area of the plot circle |
| `n_stems_ha` | stems/ha | both | living stems, counted on the reference patch (see below) |
| `dbh_min_cm`, `dbh_mean_cm`, `dbh_max_cm` | cm | both | DBH of living stems; mean over the patch stems |
| `basal_area_m2_ha` | m²/ha | both | basal area of living stems |
| `volume_growth_m3_ha_yr` | m³/ha/yr | both | volume increment of the species: the official NBI tree increments × stems per ha; the species values of a plot add up to the official plot value |
| `dbh_growth_min_cm`, `_mean_cm`, `_max_cm` | cm over the interval | NBI7 | survivors: DBH(NBI7) − DBH(NBI6) |
| `recruitment_stems_ha` | stems/ha over the interval | NBI7 | new trees ≥ 5 cm inside the smaller of the two circles |
| `harvest_stems_ha` | stems/ha over the interval | NBI7 | NBI6-living trees of the species harvested by NBI7 (fate codes 1, 11) |
| `mortality_stems_ha` | stems/ha over the interval | NBI7 | NBI6-living trees of the species dead by NBI7: removed (fate codes 2, 3, 8, 9) or standing dead (NBI7 tree class 5) |

**Living trees:** NBI6 tree class 1–3, NBI7 class 1–4, DBH ≥ 5 cm

**Dynamic variables** (the last four groups) exist only on NBI7 rows of permanent plots. They are **NA, never 0, on all NBI6 rows** and on non-permanent plots, where trees cannot be re-identified. Harvest and mortality count each tree under its NBI6 species code.

**Forecasts for NBI8:** forecasts give a value for each year Y from 2022 to 2026. Stem numbers, basal area and DBH are the state at the end of year Y. DBH growth, recruitment, harvest and mortality are annual, not cumulative: they cover year Y alone, not the period since NBI7 (cm/yr for DBH growth, stems/ha/yr for the others). Volume growth is the increment of year Y, in m³/ha/yr as above.

**Rows with 0 stems:** on 318 NBI7 rows of permanent plots, `n_stems_ha` is 0: the species had living trees in NBI6 but all of them were harvested or died by NBI7. Basal area and volume growth are 0, DBH and DBH growth are empty, and recruitment is 0 (empty where the NBI7 forest area is 0, e.g. a clear-cut plot).

**Plot-size standardisation:** NBI plots are circles of 5–20 m radius, so raw counts are not comparable. Every plot is put on one reference patch of **0.1257 ha** (the 20 m circle): each tree counts `round(stems_per_ha × 0.1257)` times, with largest-remainder rounding so that plot totals stay unbiased. Stem numbers and basal area are these patch sums ÷ 0.1257 ha: the stem columns are multiples of 1 / 0.1257 ≈ 7.96 stems/ha, and round(value × 0.1257) is the number of stems on the patch. Recruitment uses only new trees inside the smaller of the NBI6 and NBI7 circles.

Why plots, rows and values are missing is explained in [`missing_data/README.md`](https://github.com/future-forests/forecast-challenge/blob/main/missing_data/README.md) of the code repository.

## nbi_environment.csv

One row per plot: every forcing is a mean over the INSPIRE 1 km cell that holds the plot.

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number |
| `inspire_1km_cell` | | INSPIRE grid | EEA code of the 1 km cell, e.g. `1kmE3960N3200`: lower-left corner in km, ETRS89-LAEA (EPSG:3035) |
| `elevation_m` | m | ASTER GDEM v3 | mean elevation |
| `slope_deg` | ° | ASTER GDEM v3 | mean Horn (1981) slope (30 m spacing) |
| `soil_wrb_group` | | SoilGrids 2.0 | most frequent WRB (2006) reference soil group |
| `clay_<d>_pct`, `silt_<d>_pct`, `sand_<d>_pct` | % | SoilGrids 2.0 | mean texture of the fine earth fraction (< 2 mm) |
| `ph_h2o_<d>` | pH | SoilGrids 2.0 | mean pH in water |

`<d>` is one of the six SoilGrids depths: `0_5cm`, `5_15cm`, `15_30cm`, `30_60cm`, `60_100cm`, `100_200cm`. For 5 plots, no SoilGrids texture or pH data exist in the 1 km cell: these columns are empty.

## nbi_climate.csv

One row per **plot × year × month**, January 1979 – November 2026, for every plot

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number |
| `year`, `month` | | | calendar month |
| `n_days` | days | | days of the month with AgERA5 data |
| `complete_month` | | | `True` when `n_days` equals the number of days in the month (all months in this version) |
| `temp_mean_c` | °C | AgERA5 | mean of the daily mean air temperature at 2 m |
| `temp_max_mean_c` | °C | AgERA5 | mean of the daily maximum air temperature at 2 m |
| `temp_min_mean_c` | °C | AgERA5 | mean of the daily minimum air temperature at 2 m |
| `precip_sum_mm` | mm | AgERA5 | monthly total precipitation |
| `rel_humidity_mean_pct` | % | AgERA5, derived | mean daily relative humidity |
| `vpd_mean_kpa` | kPa | AgERA5, derived | mean daily vapour pressure deficit |
| `cloud_cover_mean_pct` | % | AgERA5 | mean daily total cloud cover |
| `solar_radiation_sum_mj_m2` | MJ/m² | AgERA5 | monthly total downward shortwave radiation |
| `longwave_radiation_sum_mj_m2` | MJ/m² | ERA5-Land | monthly total downward longwave radiation |
| `wind_speed_mean_m_s` | m/s | AgERA5 | mean daily wind speed at 10 m |
| `pet_sum_mm` | mm | AgERA5 | monthly total FAO-56 reference evapotranspiration |
| `cmi_sum_mm` | mm | AgERA5, derived | climate moisture index, `precip_sum_mm` − `pet_sum_mm` |
| `surface_pressure_mean_kpa` | kPa | ERA5-Land | monthly mean surface air pressure |

**Monthly values:** AgERA5 is daily and is aggregated to months: fluxes are summed over the days, state variables are averaged, and monthly maximum and minimum temperature are the means of the daily maxima and minima. Relative humidity and vapour pressure deficit are computed per day following FAO-56 (Allen et al. 1998), then averaged. ERA5-Land is used as monthly means: surface pressure as is, and longwave radiation as the mean daily total × `n_days`. The ERA5-Land values of October and November 2026 are preliminary.

**Cells:** AgERA5 and ERA5-Land share a 0.1° grid (about 11 × 7 km). Each plot takes the cell that holds the centre of its 1 km cell: 3,181 plots lie in 431 cells. For 88 coastal plots without ERA5-Land data, pressure and longwave radiation come from the nearest ERA5-Land cell with data. No noise is added.

## Licence and terms of use

The tables are licensed under **CC BY 4.0** (see `LICENSE`). Please cite this dataset (see its Zenodo record for the citation and DOI) together with the sources below, whose terms also apply:

- **NBI6 and NBI7** (Stichting Probos, public NBI databases): any publication using these data must include an acknowledgement to the Dutch Ministry of Agriculture, Fisheries, Food Security and Nature (LVVN) and cite Schelhaas et al. (2022), *Zevende Nederlandse Bosinventarisatie*, WOt-rapport 142.
- **AgERA5 v2.0:** Boogaard et al. (2020), C3S Climate Data Store, doi:10.24381/cds.6c68c9bb
- **ERA5-Land monthly means:** Muñoz Sabater (2019), C3S Climate Data Store, doi:10.24381/cds.68d2bb30. Contains modified Copernicus Climate Change Service information (2026). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- **ASTER GDEM v3:** NASA/METI/AIST/Japan Spacesystems and U.S./Japan ASTER Science Team (2019), doi:10.5067/ASTER/ASTGTM.003
- **SoilGrids 2.0:** Poggio et al. (2021), SOIL 7, 217–240, doi:10.5194/soil-7-217-2021
- **INSPIRE grid:** Directive 2007/2/EC; Mauri, Strona & San-Miguel-Ayanz (2017), Scientific Data 4, 160123, doi:10.1038/sdata.2016.123
