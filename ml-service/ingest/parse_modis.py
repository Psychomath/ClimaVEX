"""Parses a downloaded MOD13A3 HDF4-EOS granule for one region's NDVI.

Real gotcha, found by inspecting an actual downloaded file rather than
trusting the docs: the `scale_factor` attribute is a **divisor** here
(raw / scale_factor = NDVI), not a multiplier like NetCDF's CF convention —
using it as a multiplier gives nonsense values (~20 million instead of
~0.2). Verified against a real granule: raw pixel values ~1900-2700,
scale_factor 10000 → NDVI ~0.19-0.27, which is the right order of magnitude
for sparse summer vegetation and matches Sentinel-2's real reading for the
same farm/period (0.14) closely enough given the resolution/method gap.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from pyhdf.SD import SD, SDC

from .modis import pixel_for, tile_for
from .regions import Region

NDVI_DATASET = "1 km monthly NDVI"


def parse_ndvi(region: Region, granule_path: Path) -> float | None:
    h, v = tile_for(region)
    row, col = pixel_for(region, h, v)

    hdf = SD(str(granule_path), SDC.READ)
    try:
        ds = hdf.select(NDVI_DATASET)
        scale_factor = ds.attributes()["scale_factor"]
        fill_value = ds.attributes()["_FillValue"]

        # 3x3 window average around the region's pixel, same pattern as the
        # Sentinel-2/ERA5 ingestion — smooths single-pixel noise a little.
        window = np.array(
            ds[max(0, row - 1) : row + 2, max(0, col - 1) : col + 2],
            dtype=float,
        )
        valid = window[window != fill_value]
        if valid.size == 0:
            return None
        return round(float(valid.mean() / scale_factor), 4)
    finally:
        hdf.end()
