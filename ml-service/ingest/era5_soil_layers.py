"""Raw ERA5 soil water for all three upper soil layers, monthly, per region.

WHY THIS EXISTS. The deployed forecast targeted layer 1 (0-7cm) as
`soil_moisture_pct`, i.e. after parse_era5's wilting-point/field-capacity
rescale and its clamp to [0, 100]. Two problems with that as a forecast target:

  - The clamp throws information away: every dry month below the flat 0.10
    m3/m3 wilting point reads exactly 0%, so the target cannot distinguish a
    dry month from a very dry one (7% of region-months).
  - 0-7cm is the layer with the SHORTEST memory -- it answers to last week's
    rain. Crops draw on the root zone, and deeper layers integrate water over
    longer periods, which is exactly the property a 1-month forecast needs.

So this pulls swvl1 (0-7cm), swvl2 (7-28cm) and swvl3 (28-100cm) as raw
volumetric water content (m3/m3), no rescale, no clamp. Anomalies are later
taken on the raw values; a z-score is invariant to the rescale anyway, so
nothing is lost by skipping it.

Same product, grid and region boxes as build_history.py's ERA5 pull
(monthly means, era5.area_for), so the layer-1 values here must reproduce
era5_monthly.json's soilMoisturePct once put through the flat constant --
main() checks exactly that before writing anything.

Run (from ml-service/, needs CDS_API_KEY in ../.env):
    python -m ingest.era5_soil_layers
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import xarray as xr
from dotenv import load_dotenv

from .era5 import area_for, get_client
from .parse_era5 import soil_moisture_pct_from_m3m3
from .regions import TRAINING_REGIONS, Region

ML_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ML_DIR / "artifacts" / "era5"
HISTORY_DIR = ML_DIR / "artifacts" / "history"
OUTPUT_PATH = HISTORY_DIR / "era5_soil_layers.json"

LAYERS = {
    "swvl1": "volumetric_soil_water_layer_1",  # 0-7cm
    "swvl2": "volumetric_soil_water_layer_2",  # 7-28cm
    "swvl3": "volumetric_soil_water_layer_3",  # 28-100cm
}
YEARS = [str(y) for y in range(2018, 2027)]
LAST_MONTH = (2026, 7)  # matches build_history.LAST_MONTH
WORKERS = 4  # matches build_history.ERA5_WORKERS -- CDS throttles per user

# Downloads run 4 at a time, but netCDF4/HDF5 reads are not thread-safe: two
# concurrent opens failed with "Can't open HDF5 attribute" on files that read
# fine on their own. Serialize the read, keep the download parallel.
_READ_LOCK = threading.Lock()


def _open(path: Path) -> xr.Dataset:
    # All three layers share one step type, so CDS may return a bare netCDF
    # rather than the zip-of-two-files that mixed instant/accumulated requests
    # produce. Handle both rather than assume.
    if not zipfile.is_zipfile(path):
        return xr.open_dataset(path)
    extract_dir = path.with_suffix("")
    extract_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(path) as z:
        z.extractall(extract_dir)
    files = list(extract_dir.glob("*.nc"))
    return xr.merge([xr.open_dataset(f) for f in files])


def fetch_region(region: Region) -> tuple[str, list[dict]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / f"{region.id}-soil-layers-{YEARS[0]}-{YEARS[-1]}.nc"
    try:
        if not target.exists():
            get_client().retrieve(
                "reanalysis-era5-single-levels-monthly-means",
                {
                    "product_type": ["monthly_averaged_reanalysis"],
                    "variable": list(LAYERS.values()),
                    "year": YEARS,
                    "month": [f"{m:02d}" for m in range(1, 13)],
                    "time": ["00:00"],
                    "area": area_for(region),
                    "data_format": "netcdf",
                    "download_format": "unarchived",
                },
                str(target),
            )
        with _READ_LOCK:
            ds = _open(target).load()
    except Exception as exc:  # noqa: BLE001 - one bad region shouldn't kill the run
        print(f"  {region.name}: FAILED ({type(exc).__name__}: {exc})")
        return region.id, []

    records = []
    for i in range(ds.sizes["valid_time"]):
        stamp = str(ds["valid_time"].values[i])
        year, month = int(stamp[:4]), int(stamp[5:7])
        if (year, month) > LAST_MONTH:
            continue
        # Spatial mean over the box, the same reduction parse_era5 applies.
        records.append(
            {"year": year, "month": month}
            | {key: round(float(ds[key].isel(valid_time=i).mean()), 5) for key in LAYERS}
        )
    records.sort(key=lambda r: (r["year"], r["month"]))
    print(f"  {region.name}: {len(records)} months")
    return region.id, records


def check_against_history(layers: dict[str, list[dict]]) -> None:
    """Layer 1 through the flat constant must match era5_monthly.json -- same
    product, same boxes. A mismatch means this is not the data the rest of the
    pipeline was built on, and nothing downstream should use it."""
    history = json.loads((HISTORY_DIR / "era5_monthly.json").read_text(encoding="utf-8"))
    worst, compared = 0.0, 0
    for region_id, records in layers.items():
        by_month = {(r["year"], r["month"]): r for r in history.get(region_id, [])}
        for r in records:
            old = by_month.get((r["year"], r["month"]))
            if old is None:
                continue
            pct = soil_moisture_pct_from_m3m3(r["swvl1"])
            worst = max(worst, abs(pct - old["soilMoisturePct"]))
            compared += 1
    print(f"\nConsistency check: {compared} region-months, max |layer-1 pct diff| = {worst:.2f} points")
    # 0.2 points allows for rounding (history stores 1 decimal, this 5 decimals
    # of m3/m3); anything larger is a different dataset.
    if compared == 0 or worst > 0.2:
        raise SystemExit("Layer-1 values do not reproduce era5_monthly.json -- refusing to write.")


def main() -> None:
    load_dotenv(ML_DIR.parent / ".env")
    print(f"ERA5 soil layers for {len(TRAINING_REGIONS)} regions ({WORKERS} concurrent)...")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        layers = dict(pool.map(fetch_region, TRAINING_REGIONS))
    missing = [rid for rid, recs in layers.items() if not recs]
    if missing:
        raise SystemExit(f"No data for {missing} -- refusing to write a partial history.")
    check_against_history(layers)
    OUTPUT_PATH.write_text(json.dumps(layers, indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
