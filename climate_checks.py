#############################################################################
######  Checks of the climate table: coverage, completeness, ranges    ######
#############################################################################

from climate_sources import MONTHLY


def check_climate_table(table, locations):
    """Coverage, completeness and range checks; prints a summary."""
    located = set(locations.index[locations["x"].notna()])
    assert set(table["plot_id"]) == located, "plots differ from the located forecast plots"
    n_months = table.groupby("plot_id").size()
    assert n_months.nunique() == 1, "every plot needs the same months"
    assert not table.duplicated(["plot_id", "year", "month"]).any(), "one row per plot × month"
    values = table[list(MONTHLY)]
    assert values.notna().all().all(), "missing climate values"
    ranges = {"temp_mean_c": (-30, 40), "temp_max_mean_c": (-30, 45), "temp_min_mean_c": (-40, 35),
              "precip_sum_mm": (0, 1000), "rel_humidity_mean_pct": (0, 100), "vpd_mean_kpa": (0, 5),
              "cloud_cover_mean_pct": (0, 100), "solar_radiation_sum_mj_m2": (0, 1000),
              "longwave_radiation_sum_mj_m2": (0, 1500), "wind_speed_mean_m_s": (0, 30),
              "pet_sum_mm": (0, 300), "surface_pressure_mean_kpa": (90, 106)}
    for col, (lo, hi) in ranges.items():
        n_bad = int(((table[col] < lo) | (table[col] > hi)).sum())
        if n_bad:
            raise ValueError(f"{col}: {n_bad} values outside [{lo}, {hi}]")
    order = ((table["temp_min_mean_c"] > table["temp_mean_c"])
             | (table["temp_mean_c"] > table["temp_max_mean_c"]))
    if order.any():
        raise ValueError(f"{int(order.sum())} months with mean temperature outside min..max")
    first = table.iloc[0]
    last = table.iloc[n_months.iloc[0] - 1]
    incomplete = table.loc[~table["complete_month"], ["year", "month", "n_days"]].drop_duplicates()
    print(f"{table['plot_id'].nunique()} plots × {n_months.iloc[0]} months "
          f"({first.year}-{first.month:02d} .. {last.year}-{last.month:02d}) = {len(table):,} rows")
    print("Incomplete months: " + (", ".join(f"{r.year}-{r.month:02d} ({r.n_days} days)"
                                             for r in incomplete.itertuples()) or "none"))
