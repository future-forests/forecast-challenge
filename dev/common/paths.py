#############################################################################
######  File and directory paths of the code (dev/), in one place     ######
#############################################################################
#
# Paths are relative to the dev/ folder: run the scripts from there
# (dev/README.md, "Build the tables"). The download folders can be changed on the
# command line (--dir); the file names inside them are defined here too.
#

from pathlib import Path

DATA_DIR = Path("data")
OUTPUT_DIR = Path("output")

# ---- NBI tables (in git; README, "Inputs") ------------------------------------
NBI6_TREES = DATA_DIR / "NBI6_boomgegevens.csv"  # Access data_NBI6_boomgegevens
NBI6_PLOTS = DATA_DIR / "NBI6_plotmetingen.csv"
NBI7_TREES = DATA_DIR / "NBI7_boomgegevens.csv"
NBI7_PLOTS = DATA_DIR / "NBI7_plotmetingen.csv"  # also plot_number_old (replacement plots)
PERMANENT_PLOTS = DATA_DIR / "NBI6_NBI7_permanent.csv"  # data_permanent_NBI6_NBI7

# ---- plot coordinates (confidential, gitignored) ------------------------------
PLOT_COORDINATES = DATA_DIR / "NBI7_coordinates.xlsx"  # sheet plotdata: plotnummer, x, y

# ---- downloaded forcing inputs (gitignored) -------------------------------------
ENVIRONMENT_DIR = DATA_DIR / "environment"  # download_environment.py --dir
ASTER_SUBDIR = "aster_gdem_v3"
SOILGRIDS_SUBDIR = "soilgrids"
ASTER_DIR = ENVIRONMENT_DIR / ASTER_SUBDIR
SOILGRIDS_DIR = ENVIRONMENT_DIR / SOILGRIDS_SUBDIR
CLIMATE_DIR = ENVIRONMENT_DIR / "climate"  # download_climate.py --dir
AGERA5_SUBDIR = "agera5"
ERA5_LAND_SUBDIR = "era5_land_monthly"

# ---- outputs (gitignored, published on Zenodo) ----------------------------------
FORECAST_TABLE = OUTPUT_DIR / "nbi_forecast.csv"
ENVIRONMENT_TABLE = OUTPUT_DIR / "nbi_environment.csv"
CLIMATE_TABLE = OUTPUT_DIR / "nbi_climate.csv"
CHECKS_DIR = OUTPUT_DIR / "checks"  # distribution figures of the forecast table
MISSING_DATA_DIR = Path("../missing_data")  # not in git: why plots, rows and values are missing

# ---- Zenodo archive (release_zenodo.py) -----------------------------------------
ZENODO_DIR = Path("zenodo")  # in git: README and licence packed with the tables
ZENODO_DESCRIPTION = ZENODO_DIR / "description.html"  # description of the Zenodo record (not packed)
SPECIES_CODES = Path("../species_codes.csv")  # in git, root folder
ARCHIVE_FOLDER = "dutch-forecast-challenge-pilot"  # top folder inside the zip
ARCHIVE_ZIP = OUTPUT_DIR / "zenodo" / f"{ARCHIVE_FOLDER}.zip"
ARCHIVE_FILES = [ZENODO_DIR / "README.md", ZENODO_DIR / "LICENSE",
                 FORECAST_TABLE, ENVIRONMENT_TABLE, CLIMATE_TABLE, SPECIES_CODES]


# ---- file names inside the download folders -------------------------------------
ASTER_TILE_PREFIX = "ASTGTMV003_"
ASTER_TILE_SUFFIX = "_dem.tif"
SOILGRIDS_WRB_RASTER = "wrb/MostProbable.tif"  # most probable WRB (2006) reference soil group
SOILGRIDS_WRB_LEGEND = "wrb/MostProbable.rat.json"


def aster_tile_file(aster_dir, tile):
    """ASTER GDEM v3 tile, e.g. <aster_dir>/ASTGTMV003_N52E005_dem.tif."""
    return Path(aster_dir) / f"{ASTER_TILE_PREFIX}{tile}{ASTER_TILE_SUFFIX}"


def soilgrids_layer_file(soilgrids_dir, prop, depth, statistic):
    """SoilGrids layer, e.g. <soilgrids_dir>/clay/clay_0-5cm_mean.tif."""
    return Path(soilgrids_dir) / prop / f"{prop}_{depth}_{statistic}.tif"


def agera5_zip(climate_dir, name, year, first_month, last_month):
    """AgERA5 download of one variable and year, e.g. agera5/tas_2020_01-12.zip."""
    months = f"{first_month:02d}-{last_month:02d}"
    return Path(climate_dir) / AGERA5_SUBDIR / f"{name}_{year}_{months}.zip"


def agera5_zips(climate_dir, name):
    """All AgERA5 downloads of one variable, sorted by name (year, months)."""
    return sorted((Path(climate_dir) / AGERA5_SUBDIR).glob(f"{name}_*.zip"))


def era5_land_file(climate_dir, name):
    """ERA5-Land monthly means of one variable, e.g. era5_land_monthly/era5land_monthly_sp.nc."""
    return Path(climate_dir) / ERA5_LAND_SUBDIR / f"era5land_monthly_{name}.nc"
