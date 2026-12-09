#############################################################################
######  Coordinate reference systems (CRS), CRS transformations and    ######
######  the INSPIRE 1 km grid                                          ######
#############################################################################
#
# Exact plot coordinates are confidential. They are read only by
# plot_locations.load_plot_locations, which reduces them to the INSPIRE 1 km
# cell of the plot.
#

from pyproj import CRS, Transformer

PLOT_CRS = "EPSG:28992"  # Amersfoort / RD New: NBI plot coordinates
WGS84 = "EPSG:4326"  # latitude / longitude: ASTER tiles, AgERA5, ERA5-Land, download boxes

# ---- INSPIRE 1 km grid ------------------------------------------------------
# Plots are aggregated to the INSPIRE-compliant 1 km × 1 km grid (Directive
# 2007/2/EC), as in EU-Forest (Mauri et al. 2017, doi:10.1038/sdata.2016.123).
# Cell codes follow the EEA reference grid: 1kmE<easting km>N<northing km> of
# the lower-left corner, e.g. 1kmE3960N3200.
INSPIRE_CRS = "EPSG:3035"  # ETRS89-LAEA
INSPIRE_CELL_M = 1000.0


def transformer(src_crs, dst_crs):
    """
    pyproj Transformer from src_crs to dst_crs (any form pyproj accepts:
    "EPSG:…" or a rasterio CRS). Always (x, y) order: (easting, northing) or
    (longitude, latitude).
    """
    return Transformer.from_crs(CRS.from_user_input(src_crs),
                                CRS.from_user_input(dst_crs), always_xy=True)


def inspire_cell_code(cell_e, cell_n):
    """EEA reference grid code of the 1 km cell with lower-left corner (m)."""
    return f"1kmE{int(cell_e // 1000)}N{int(cell_n // 1000)}"
