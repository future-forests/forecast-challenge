"""
File names (common/paths.py) and the download scripts that use them. No request is
sent: only the request dictionaries and target files are checked.
"""
import zipfile
from pathlib import Path

import download_climate
import download_environment
from common.paths import (
    agera5_zip,
    agera5_zips,
    aster_tile_file,
    era5_land_file,
    soilgrids_layer_file,
)


def test_file_names(tmp_path):
    assert aster_tile_file("a", "N52E005") == Path("a/ASTGTMV003_N52E005_dem.tif")
    assert soilgrids_layer_file("s", "clay", "0-5cm", "mean") == Path("s/clay/clay_0-5cm_mean.tif")
    assert agera5_zip("c", "tas", 2020, 1, 12) == Path("c/agera5/tas_2020_01-12.zip")
    assert era5_land_file("c", "sp") == Path("c/era5_land_monthly/era5land_monthly_sp.nc")
    (tmp_path / "agera5").mkdir()
    for name in ("tas_2021_01-03.zip", "tas_2020_01-12.zip", "tasmax_2020_01-12.zip"):
        (tmp_path / "agera5" / name).touch()
    found = [p.name for p in agera5_zips(tmp_path, "tas")]
    assert found == ["tas_2020_01-12.zip", "tas_2021_01-03.zip"]  # sorted, no tasmax


# ---- download_climate -----------------------------------------------------------
def test_climate_tasks(tmp_path):
    tasks = download_climate.tasks((2019, 11), (2020, 2), tmp_path)
    agera5 = [t for t in tasks if t[0] == download_climate.AGERA5]
    assert len(agera5) == 2 * 9 and len(tasks) == 2 * 9 + 2  # 2 years × 9 variables + 2 ERA5-Land
    dataset, request, target, needed = agera5[0]
    assert target == tmp_path / "agera5" / "tas_2019_11-12.zip" and needed
    assert request["variable"] == "2m_temperature" and request["statistic"] == ["24_hour_mean"]
    assert request["month"] == ["11", "12"]
    era5 = {t[2].name: t[1] for t in tasks if t[0] == download_climate.ERA5_LAND}
    assert era5["era5land_monthly_strd.nc"]["product_type"] == [
        "monthly_averaged_reanalysis_by_hour_of_day"]


def test_agera5_complete(tmp_path):
    target = tmp_path / "tas_2020_01-01.zip"
    with zipfile.ZipFile(target, "w") as z:
        z.writestr("Temperature-Air-2m-Mean-24h_C3S-glob-agric_AgERA5_20200131_final-v2.0.nc", b"")
    assert download_climate.agera5_complete(target, 2020, 1)
    assert not download_climate.agera5_complete(target, 2020, 2)


# ---- download_environment ------------------------------------------------------------
def test_aster_tiles_of_the_box():
    tiles = download_environment.aster_tiles()
    assert len(tiles) == 4 * 5
    assert (tiles[0], tiles[-1]) == ("N50E003", "N53E007")


def test_soilgrids_requests(tmp_path, monkeypatch):
    calls = []

    def fake_cut_vrt(url, target, box):
        calls.append((url, target))
        target.parent.mkdir(parents=True, exist_ok=True)

    class Legend:
        content = b"{}"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(download_environment, "cut_vrt", fake_cut_vrt)
    monkeypatch.setattr(download_environment.requests, "get", lambda url, timeout: Legend())
    download_environment.download_soilgrids(tmp_path)
    base, out = download_environment.SOILGRIDS_URL, tmp_path / "soilgrids"
    assert len(calls) == 4 * 6 + 1
    assert calls[0] == (f"{base}/clay/clay_0-5cm_mean.vrt", out / "clay" / "clay_0-5cm_mean.tif")
    assert calls[-1] == (f"{base}/wrb/MostProbable.vrt", out / "wrb" / "MostProbable.tif")
    assert (out / "wrb" / "MostProbable.rat.json").exists()
