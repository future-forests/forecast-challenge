#############################################################################
######  Check figures of the forecast table: matplotlib style, survey  ######
######  colours and distribution panels (NBI6 vs NBI7)                 ######
#############################################################################

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from nbi.inventory import SURVEYS

# Distribution figures: (stem, title, ((label, column, grain), ...)).
# grain "plot" = one row per (survey, plot_id); else all species rows.
DISTRIBUTION_GROUPS = (
    ("year", "Survey year", (("Year", "year", "plot"),)),
    ("plot_area", "Plot area (ha)", (("Plot area", "plot_area_ha", "plot"),)),
    ("n_stems", "Stems on the 0.1257 ha patch (species)",
     (("Stems", "n_stems_patch", "species"),)),
    ("dbh", "DBH (cm, species)",
     (("DBH min", "dbh_min_cm", "species"), ("DBH mean", "dbh_mean_cm", "species"),
      ("DBH max", "dbh_max_cm", "species"))),
    ("basal_area", "Basal area (m²/ha, species)",
     (("Basal area", "basal_area_m2_ha", "species"),)),
    ("volume_growth", "Volume growth (m³/ha/yr, species)",
     (("Volume growth", "volume_growth_m3_ha_yr", "species"),)),
    ("dbh_growth", "DBH growth NBI6→NBI7 (cm, species)",
     (("DBH growth min", "dbh_growth_min_cm", "species"),
      ("DBH growth mean", "dbh_growth_mean_cm", "species"),
      ("DBH growth max", "dbh_growth_max_cm", "species"))),
    ("recruitment", "Recruitment NBI6→NBI7 (stems/ha, species)",
     (("Recruitment", "recruitment_stems_ha", "species"),)),
    ("harvest_mortality", "Harvest / mortality NBI6→NBI7 (stems on patch, species)",
     (("Harvest", "harvest_stems_patch", "species"),
      ("Mortality", "mortality_stems_patch", "species"))),
)
SURVEY_COLORS = {"NBI6": "#2a78d6", "NBI7": "#eb6834"}  # categorical slots 1, 2


def _style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color("#b5b4ae")
    ax.spines["bottom"].set_color("#b5b4ae")
    ax.tick_params(colors="#52514e", labelsize=8)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.6)
    ax.set_axisbelow(True)


def _distribution_panel(ax, out, col, grain, title):
    data = out.drop_duplicates(["survey", "plot_id"]) if grain == "plot" else out
    series = {
        s: pd.to_numeric(data.loc[data["survey"] == s, col], errors="coerce")
        .astype(float).dropna()
        for s in SURVEYS
    }
    series = {s: v for s, v in series.items() if not v.empty}
    _style_axes(ax)
    ax.set_title(title, fontsize=9, color="#0b0b0b", loc="left")
    ax.set_ylabel("count", fontsize=8, color="#52514e")
    if not series:
        return
    if col == "year":
        for s, v in series.items():
            c = v.astype(int).value_counts().sort_index()
            ax.bar(c.index, c.values, color=SURVEY_COLORS[s], width=0.8, label=s)
        ax.set_xticks(sorted({y for v in series.values() for y in v.astype(int)}))
        ax.tick_params(axis="x", rotation=45)
    else:
        allv = pd.concat(series.values())
        # Shared bins over the 0.1–99.9 % range; outliers clipped into the end bins.
        lo, hi = allv.quantile(0.001), allv.quantile(0.999)
        bins = np.linspace(lo, hi if hi > lo else lo + 1, 41)
        for s, v in series.items():
            ax.hist(v.clip(lo, hi), bins=bins, histtype="step", linewidth=1.5,
                    color=SURVEY_COLORS[s], label=f"{s} (n={len(v):,})")
    ax.set_xlabel(col, fontsize=8, color="#52514e")
    ax.legend(fontsize=7, frameon=False)


def plot_numeric_distributions(out, figures_dir):
    """Grouped distribution PNGs (NBI6 vs NBI7) under figures_dir."""
    figures_dir = Path(figures_dir)
    figures_dir.mkdir(parents=True, exist_ok=True)
    for stem, fig_title, panels in DISTRIBUTION_GROUPS:
        n = len(panels)
        ncols = min(n, 3)
        fig, axes = plt.subplots(1, ncols, figsize=(4.5 * ncols, 3.4), squeeze=False)
        for ax, (label, col, grain) in zip(axes[0], panels):
            _distribution_panel(ax, out, col, grain, fig_title if n == 1 else label)
        if n > 1:
            fig.suptitle(fig_title, fontsize=10, x=0.01, ha="left")
        fig.tight_layout()
        fig.savefig(figures_dir / f"dist_{stem}.png", dpi=120)
        plt.close(fig)
