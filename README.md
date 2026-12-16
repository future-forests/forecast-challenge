<p align="center">
  <a href="https://uni-freiburg.de/"><img src="logos/university_freiburg.png" alt="University of Freiburg" height="50"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://uni-freiburg.de/futureforests-en/"><img src="logos/futureforests.png" alt="Future Forests" height="50"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://ecoforecast.org/european-ecological-forecasting-initiative/"><img src="logos/efi_europe.png" alt="European Ecological Forecasting Initiative (EEFI)" height="50"></a>
</p>

# Future Forests Forecast Challenge

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24829105.svg)](https://doi.org/10.5281/zenodo.24829105)

Predicting forest dynamics under climate change comes with many uncertainties, from climate and model structure to forest management. A robust way to test models is against data that are not yet available.  In this challenge, modelling groups forecast the next cycle of a National Forest Inventory (NFI) before its data are released, and the forecasts are then scored against the new measurements.

## Dutch Pilot

The pilot uses the Dutch NFI (NBI), with about 3000 forest plots measured in the last two available inventories (NBI-6 and NBI-7). From these, participants forecast plot-level forest attributes for NBI-8 (fieldwork 2022–2026), and the forecasts are scored once NBI-8 is released.

The challenge will later be extended to the NFIs of other countries.

## 1. What you receive

The data are on Zenodo: [doi:10.5281/zenodo.24829105](https://doi.org/10.5281/zenodo.24829105) (CC BY 4.0). This DOI always opens the latest version. There are three tables, joined on `plot_id`. The archive README defines every column and unit. The download is about 62 MB zipped and 173 MB unzipped (almost all of it is the climate table).

| Table | One row per | Content |
|-------|-------------|---------|
| Inventory (`nbi_forecast.csv`) | plot × survey × species | Surveys NBI-6 (2012–2013) and NBI-7 (2017–2021); stem numbers, basal area and volume growth (per ha) and DBH (min, mean, max), standardised to a common 0.1257 ha patch; on permanent plots: DBH growth, recruitment, harvest and mortality between NBI-6 and NBI-7 |
| Environment (`nbi_environment.csv`)(*) | plot | Elevation and slope (ASTER GDEM); WRB soil group, and clay, silt, sand and pH at six depths (SoilGrids) |
| Climate (`nbi_climate.csv`) | plot × month | January 1979 – November 2026: mean, minimum and maximum temperature, precipitation, relative humidity, vapour pressure deficit, cloud cover, shortwave and longwave radiation, wind speed, reference evapotranspiration, climate moisture index, surface pressure (AgERA5, ERA5-Land) |

(*) Plot coordinates are not shared, for privacy and legal reasons. Instead, we provide environmental data computed on the INSPIRE grid (`inspire_1km_cell`, ETRS89-LAEA) for each plot.

`nbi_forecast.csv` holds 3181 plots: the 3116 plots with NBI-7 rows, which are the plots to forecast (2789 of them also have NBI-6 rows, and 1402 are permanent: remeasured at the same location as in NBI-6, with trees re-identified), and 65 plots with NBI-6 rows only, which NBI-7 found deforested, not forest or without living trees. Every plot has environment and climate data.

Need another variable? Write an [issue](https://github.com/future-forests/forecast-challenge/issues/new/choose) or send us an ([e-mail](#support)).

## 2. Generate predictions

- **Any approach:** process-based, statistical, machine learning, hybrid
- **Any subset** of the 3116 plots is accepted; all plots are encouraged.
- **Provide a distribution** (ensemble) or **a single value**. A single value is taken as the mean of a distribution. The spread assumed around it will be determined later.

## 3. File format

Submit one pair of files per model. You may submit several models. The `model_id` has three characters (e.g. `IL1`).

| File | Content |
|------|---------|
| `<model_id>.csv.gz` | Predictions in **long format** (not wide like `nbi_forecast.csv`), with the columns `plot_id`, `species_code`, `year`, `variable`, `member`, `prediction` |
| `<model_id>_description.txt` | Plain text: the model, how it was initialised, how the members were generated (which sources of uncertainty they cover), and **a mapping from your species to the species codes of the output** |

- **Plots:** the 3116 plots with NBI-7 rows in `nbi_forecast.csv`
- **Species:** `species_code` is the NBI species code, as in `nbi_forecast.csv`: 63 codes, listed with their scientific and Dutch names in [`species_codes.csv`](species_codes.csv) (from the NBI table `lookup_NBI-7_Boomsoort`).
- **Years:** every year 2022–2026 (end of year)
- **Variables** (names as in `nbi_forecast.csv`): `n_stems_ha`, `basal_area_m2_ha`, `dbh_min_cm`, `dbh_mean_cm`, `dbh_max_cm`, `volume_growth_m3_ha_yr`, `dbh_growth_min_cm`, `dbh_growth_mean_cm`, `dbh_growth_max_cm`, `recruitment_stems_ha`, `mortality_stems_ha`, `harvest_stems_ha`. Units are those of `nbi_forecast.csv`, except for DBH growth, recruitment, mortality and harvest: for year Y, these are **annual** values for year Y alone (cm/yr, stems/ha/yr)
- **Uncertainty:** an ensemble of N runs, **at most 100**, each member is one complete run. `member` runs from 1 to N (use 1 if you give a single value).

[`example_submission/`](example_submission/) holds two complete synthetic examples, with invented plots and values: `AB1` (an ensemble of 5 members) and `CD2` (a single value). You can check your files with [`check_submission.py`](check_submission.py) (but this is not mandatory). It needs Python 3 only; give it one file, a folder to check every `<model_id>.csv.gz` in it, or the `.zip` you will upload:

```bash
python check_submission.py /path/to/<model_id>.csv.gz
python check_submission.py /path/to/folder/
python check_submission.py /path/to/submission.zip
```

Errors break the format. Warnings point at likely mistakes, such as other units or cumulative instead of annual values.

## 4. Submission

Drop us an email when you are ready, and we’ll send you the how-to ([contact us](#support)).

## 5. Scoring

The forecasts are scored once NBI-8 is released per variable with the CRPS (continuous ranked probability score), which measures the position of the observation in the predicted distribution.

## Support

- **Technical questions** (data, file format, submission checker): open an [issue on this repository](https://github.com/future-forests/forecast-challenge/issues/new/choose)
- **Anything else:** email both `adrien.damseaux@futureforests.uni-freiburg.de` and `marta.wenta@futureforests.uni-freiburg.de`.

## This repository

| Folder or file | For | Content |
|--------|-----|---------|
| [`check_submission.py`](check_submission.py) | participants | Checks submission files, or a folder or `.zip` of them, against the format of section 3 (Python 3 only) |
| [`species_codes.csv`](species_codes.csv) | participants | The 63 NBI species codes with scientific name, Dutch name and type |
| [`example_submission/`](example_submission/) | participants | Two synthetic example submissions |
| [`missing_data/`](missing_data/) | participants | Why plots, rows and values are missing from the tables |
| [`dev/`](dev/) | developers | The code that builds the Zenodo tables from the original sources, tests, and the decisions behind the tables ([`dev/README.md`](dev/README.md)). Participants do not need it. |