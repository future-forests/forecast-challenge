<p align="center">
  <a href="https://uni-freiburg.de/"><img src="logos/university_freiburg.png" alt="University of Freiburg" height="50"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://uni-freiburg.de/futureforests-en/"><img src="logos/futureforests.png" alt="Future Forests" height="50"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://ecoforecast.org/european-ecological-forecasting-initiative/"><img src="logos/efi_europe.png" alt="European Ecological Forecasting Initiative (EEFI)" height="50"></a>
</p>

**#NOTE: Thanks to valuable feedback from the people interested in the challenge we will implement several improvements in the very beginning of 2027. Feel free to reach out if you have further comments to the current setup!**

# Future Forests Forecast Challenge

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24829105.svg)](https://doi.org/10.5281/zenodo.24829105)

Predicting forest dynamics under climate change comes with many uncertainties, from climate and model structure to forest management. 

Together with forest modellers we aim to develop a framework for validating forest models and improving forest forecasts. A robust way to test models is against data that are not yet available.  In this challenge, modelling groups forecast the next cycle of a National Forest Inventory (NFI) before its data are released, and the forecasts are then scored against the new measurements.

The Forecast Challenge will start with a Dutch pilot and plan to extend the challenge to other countries, to see how predictability varies across forests. This activity is part of the [Ecological Forecasting Initiative](https://ecoforecast.org) and its European Chapter ([EEFI](https://euro-ecoforecast.wordpress.com)).

## Dutch Pilot

The pilot uses the Netherlands NFI (NBI), with about 3000 forest plots measured in the last two available inventories (NBI-6 and NBI-7). From these, participants forecast plot-level forest attributes for NBI-8 (fieldwork 2022-2026), and the forecasts are scored once NBI-8 is released.

### 1. What you receive

Three tables are available on Zenodo ([doi:10.5281/zenodo.24829105](https://doi.org/10.5281/zenodo.24829105)):

| Table | One row per | Content |
|-------|-------------|---------|
| Inventory (`nbi_forecast.csv`) | plot × survey × species | Surveys NBI-6 (2012-2013) and NBI-7 (2017-2021), stem numbers and basal area (per ha, on a common 0.1257 ha patch), volume growth (per ha) and DBH (min, mean, max), and on permanent plots DBH growth, recruitment, harvest and mortality between NBI-6 and NBI-7 |
| Environment (`nbi_environment.csv`) | plot | Elevation and slope (ASTER GDEM), WRB soil group, and clay, silt, sand and pH at six depths (SoilGrids) |
| Climate (`nbi_climate.csv`) | plot × month | January 1979 - November 2026: mean, minimum and maximum temperature, precipitation, relative humidity, vapour pressure deficit, cloud cover, shortwave and longwave radiation, wind speed, reference evapotranspiration, climate moisture index, surface pressure (AgERA5, ERA5-Land) |

The download is about 62 MB zipped and 173 MB unzipped.

> Plot coordinates are not shared, for privacy and legal reasons. Instead, we provide environmental data aggregated on the INSPIRE grid (`inspire_1km_cell`, ETRS89-LAEA) for each plot.

Need another variable? Write an [issue](https://github.com/future-forests/forecast-challenge/issues/new/choose) or send us an [e-mail](#support).

### 2. Generate predictions and file format

We accept...

- **any approach:** process-based, statistical, machine learning, hybrid,
- **any subset** of the 3116 plots, but all plots are encouraged,
- **a distribution** (ensemble) or **a single value** as the mean of a distribution.

Submit one pair of files per model. You may submit several models. Choose a `model_id` with three characters (e.g. `IL1`).

| File | Content |
|------|---------|
| `<model_id>.csv.gz` | Predictions in **long format** (not wide like `nbi_forecast.csv`), with the columns `plot_id`, `species_code`, `year`, `variable`, `member`, `prediction` |
| `<model_id>_description.txt` | Plain text: the model, how it was initialised, how the members were generated (which sources of uncertainty they cover), and **a mapping from your species to the species codes of the output** |

More details:

- **Plots:** the 3116 plots with NBI-7 rows in `nbi_forecast.csv`
- **Species:** `species_code` is the NBI species 63 codes, listed with their scientific and Dutch names in [`species_codes.csv`](species_codes.csv)
- **Years:** every year 2022-2026 (end of year)
- **Variables** (names as in `nbi_forecast.csv`): `n_stems_ha`, `basal_area_m2_ha`, `dbh_min_cm`, `dbh_mean_cm`, `dbh_max_cm`, `volume_growth_m3_ha_yr`, `dbh_growth_min_cm`, `dbh_growth_mean_cm`, `dbh_growth_max_cm`, `recruitment_stems_ha`, `mortality_stems_ha`, `harvest_stems_ha`. Units are those of `nbi_forecast.csv`, except for DBH growth, recruitment, mortality and harvest: for year Y, these are **annual** values for year Y alone (cm/yr, stems/ha/yr)
- **Uncertainty:** an ensemble of N runs, **at most 100**, each member is one complete run. `member` runs from 1 to N (use 1 if you give a single value).

### 3. Examples and submission check

[`example_submission/`](example_submission/) holds two dummy examples, with fake plots and values: `AB1` (an ensemble of 5 members) and `CD2` (a single value).

You can check your files with [`check_submission.py`](check_submission.py) (but this is not mandatory). There are two ways to run it:

**1. With uv, straight from GitHub:** Install [uv](https://docs.astral.sh/uv/), open a new terminal, then run the checker:

```bash
uv run --no-project https://raw.githubusercontent.com/future-forests/forecast-challenge/main/check_submission.py /path/to/<model_id>.csv.gz
```

**2. From the RStudio R console**, with [uv](https://docs.astral.sh/uv/) installed:

```r
checker <- "https://raw.githubusercontent.com/future-forests/forecast-challenge/main/check_submission.py"
uv <- Sys.which("uv"); if (uv == "") uv <- path.expand("~/.local/bin/uv")  # RStudio may not find uv by itself
system2(uv, c("run", "--no-project", checker, "/path/to/<model_id>.csv.gz"))
```

Instead of `/path/to/<model_id>.csv.gz`, you can give a folder (`/path/to/folder/`) to check every `<model_id>.csv.gz` in it, e.g. all your models at once.

Errors break the format. Warnings point at likely mistakes, such as other units or cumulative instead of annual values.

### 4. Submission

Drop us [an email](#support) and we’ll send you the how-to.

### 5. Scoring

The forecasts are scored once NBI-8 is released per variable with the CRPS (continuous ranked probability score), which measures the position of the observation in the predicted distribution.

## Support

**Submission and general questions:** email both `adrien.damseaux@futureforests.uni-freiburg.de` and `marta.wenta@futureforests.uni-freiburg.de`.

**Technical questions** (data, file format, submission checker): open an [issue on this repository](https://github.com/future-forests/forecast-challenge/issues/new/choose).

## This repository

| Folder or file | Content |
|--------|---------|
| [`check_submission.py`](check_submission.py) | Checks submission files, or a folder or `.zip` of them, against the format of section 3 (Python 3 only) |
| [`species_codes.csv`](species_codes.csv) | The 63 NBI species codes with scientific name, Dutch name and type |
| [`example_submission/`](example_submission/) | Two synthetic example submissions |
| [`dev/`](dev/) | The code that builds the Zenodo tables from the original sources, tests, and the decisions behind the tables ([`dev/README.md`](dev/README.md)). Participants do not need it. |
