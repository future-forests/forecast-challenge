# LLM prompts

From 2026-11-25 on, this repository is developed with the help of a large language model. Every prompt is recorded here in order, with the decisions the LLM asked the author to make. The author reviews every change before it is committed.

---

## 2026-11-25: Claude Code (Claude Opus 5.5)

### Prompt

> I need several changes in my repo. Work through them in the order below, I will always handle the review before doing any commit.
>
> Context: We are designing a forest forecasting challenge based on National Forest Inventory (NFI) data across Europe, similar to the NEON Ecological Forecasting Challenge in the US. Modelling groups initialise process-based models (e.g. iLand, ForClim) with historical inventory data and predict the forest state at a later inventory, as a true out-of-sample validation. This repo is the pilot for the Netherlands. We have the NBI6 and NBI7 inventories. Participants will submit predictions for NBI8, expected by end of April 2027.
>
> Tasks:
> 1. Units: convert km² to ha (1 km² = 100 ha). Rename columns to make the unit explicit
> 2. Plot area: plots differ in area. Following the attached script /Users/damseaux-a/Downloads/nbi_plot_size_correction.py, standardise using round(nstemsHa × [plot area / reference area, in ha]). Tell me which interpretation you used
> 3. Merge NBI6 and NBI7 into one long dataset (survey/year column; up to two rows per plot × species). Dynamic variables are NA for NBI6, never 0. Report how many plot × species combinations appear in only one survey, and [add explicit zero rows / keep absent]
> 4. Missing data: investigate and document why data are missing for some plots (e.g. not measured, not revisited, excluded, ID mismatch), and make a figure showing the number of non-missing values per column (scripts for this won't be part of the repo, just make a folder missing_data with readme and figures)
> 5. README: rewrite it from the context above, reflecting the final state.
> 6. Remove the lon, lat from the output because they shouldn't be share wiht the participants. Be sure there is a check that the coordinates are never shared in the repo
>
> For transparency, specify that for now on I will use a LLM and make a .md with all the different prompts asked
>
> Before deciding anything that changes scientific content, ask me.

---

## 2026-11-26: Claude Code (Claude Opus 5.5)

### Prompt

> Please ask me questions if there is anything to clarify before you are taking decisions. Don't push any commits, I will review it first.
>
> Add this prompt to @LLM_PROMPTS.md
>
> Now, we need to add tools that converts different input to environmental forcings that will be used by the modellers. This is a first list:
>
> - Environmental forcing
> 	- ERA5 (monthly, up to 1979) + add an amount noise to it (all 13 variables)
> 	- elevation, slope, aspect (ASTER DEM)
> 	- soil data (matrix soil), pH, soil class from https://esdac.jrc.ec.europa.eu/
>
> The ERA5 will be done at later stage, can you download the rest, make tools to convert to one table that looks like @output/nbi_forecast_table.csv but each arrow is one environmental forcing needed by the modellers? This repo should only include the scripts use to convert those inputs into the environmental forcing table. The download part should not be included

---

## 2026-12-03: Claude Code (Claude Opus 5.5)

### Prompt

> Goal: add monthly climate data for the NBI plots in a new file, output/nbi_climate.csv.
>
> References from a colleague (do not modify):
> - Documents/FuFo/coding_course/build_era5_tables.py
> - Documents/FuFo/coding_course/nbi7_plots_agera5_daily_README.md
> - Documents/FuFo/coding_course/nbi7_plots_agera5_daily.parquet
>
> Tasks:
> 1. Rename output/nbi_environment_table.csv to output/nbi_environment.csv and
>    output/nbi_forecast_table.csv to output/nbi_forecast.csv. Keep their
>    contents unchanged and update all references in the repo.
> 2. Inspired by the colleague's script, add the climate step to this repo,
>    following its structure and coding style.
> 3. Download the daily data again from the original source (test on a few plots
>    first). Never hardcode or commit credentials. Add the download scripts for
>    the climate and environment data to the repo; the NFI download stays out.
> 4. Compare the daily data with the parquet file (plots, dates, variables,
>    units, missing values, numerical differences) and report discrepancies.
> 5. Aggregate to monthly values and write output/nbi_climate.csv, with one row
>    per plot_id, year and month, and one column per variable. Sum fluxes such as
>    precipitation, average state variables such as temperature (Tmax and Tmin:
>    mean of the daily maximum and minimum), and include units in column names.
>    Flag incomplete months. Add no noise to the climate data.
> 6. Keep all outputs out of git. I will publish them on Zenodo, and the README
>    will explain how to download them.
> 7. For safety reasons, convert the environment data to the INSPIRE grid.
>
> Please ask me questions if there is anything to clarify before you are taking decisions. Don't push any commits, I will review it first.
>
> Also add this prompt to @LLM_PROMPTS.md

---

## 2026-12-09: Claude Code (Claude Opus 5.5)

### Prompt

> # Task
>
> # 1. Remove duplication
> Make sure each of the following is defined in exactly one place and imported everywhere else:
> - file and directory paths
> - plot-ID parsing
> - CRS (coordinate reference system) functions
> - variable definitions
>
> Search the whole repository for copies, not just the file below, and report where you found them.
>
> # 2. Split `nbi_to_forecast_table_helpers.py`
> Replace it with several modules, one per role:
> - **Constants and NBI-specific loaders:** constants, variable definitions and the functions that read NBI data
> - **Generic methods and table assembly:** functions that do not depend on NBI, and the code that builds the forecast table
> - **Checks:** validation and sanity checks
> - **Matplotlib styling:** plot styles and shared plotting settings
>
> Do not keep the word "helpers" in any file name. Give each module a name that says what it contains, and avoid names like `utils` or `common`. Update every import in the repository, and remove the old file once nothing uses it.
> Do the same for environment and climate helpers
>
> # 3. Tests
> Add pytest tests so that future changes can be checked quickly:
> - Cover the new modules, especially the functions you moved or merged (plot-ID parsing, CRS functions, table assembly, checks).
> - Add at least one end-to-end test that checks the forecast table output is the same before and after the refactor. Generate the reference output **before** you change any code.
> - Use small synthetic or sample data. The tests must not depend on files outside the repository.
> - Tell me how to run them.
>
> # Constraints
> - Do not change the behaviour or the results. This is a refactor only. If you find a bug, report it and do not fix it silently.
>
> Please ask me questions if there is anything to clarify before you are taking decisions. Don't make any commits, I will review it first.
>
> Add this prompt into @LLM_PROMPTS.md

---

## 2026-12-10: Claude Code (Claude Opus 5.5)

### Prompt

> can you move the @dev/check_submission.py in the root of the repo and make it so I can check a folder with multiple models. Add this prompt to @dev/LLM_PROMPTS.md
