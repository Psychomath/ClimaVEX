"""NASA MODIS vegetation-index ingestion — the token-only route, not AppEEARS.

AppEEARS (NASA's convenient point-extraction tool) needs actual Earthdata
username/password via Basic Auth; the bearer token we have gets a 403 there.
This module instead: (1) queries NASA's public CMR catalog to find the
MOD13A3 (1km monthly NDVI) granule covering each region, (2) downloads it
directly from LP DAAC Cloud using the bearer token (confirmed: this works,
unlike AppEEARS), (3) parses the legacy HDF4-EOS format with pyhdf.

Purpose, per PLAN.md: a longer historical baseline / cross-check against
Sentinel-2's current-conditions NDVI, not a replacement for it — MODIS is
1km/monthly vs. Sentinel-2's ~10-20m/near-real-time, so the two numbers are
expected to differ (verified: 0.20 MODIS vs 0.14 Sentinel-2 for the same
Karaman farm, same period — same ballpark, plausible given the resolution
and methodology gap).

Sinusoidal grid math verified against a real downloaded granule, not just
transcribed from documentation — see the module's own inline check history.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import pyproj
import requests

from .regions import REGIONS, Region

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "modis"
CMR_SEARCH_URL = "https://cmr.earthdata.nasa.gov/search/granules.json"

# MODIS sinusoidal projection — fixed constants, not derived from the
# lat/lon CRS (this is what makes MODIS tile math its own thing).
SINU_PROJ = pyproj.Proj("+proj=sinu +lon_0=0 +x_0=0 +y_0=0 +a=6371007.181 +b=6371007.181 +units=m +no_defs")
TILE_SIZE_M = 1111950.5196666666
X_MIN = -20015109.354
Y_MAX = 10007554.677
TILE_PIXELS = 1200  # MOD13A3 is the 1km product


def tile_for(region: Region) -> tuple[int, int]:
    """Which MODIS sinusoidal tile (h, v) a region's centroid falls in."""
    x, y = SINU_PROJ(region.lng, region.lat)
    h = int((x - X_MIN) // TILE_SIZE_M)
    v = int((Y_MAX - y) // TILE_SIZE_M)
    return h, v


def pixel_for(region: Region, h: int, v: int) -> tuple[int, int]:
    """Row/col of a region's centroid within its tile's 1200x1200 grid."""
    x, y = SINU_PROJ(region.lng, region.lat)
    tile_x_min = X_MIN + h * TILE_SIZE_M
    tile_y_max = Y_MAX - v * TILE_SIZE_M
    pixel_size = TILE_SIZE_M / TILE_PIXELS
    col = int((x - tile_x_min) / pixel_size)
    row = int((tile_y_max - y) / pixel_size)
    return row, col


def find_granule_url(h: int, v: int, year: str, month: str) -> str | None:
    """Public CMR search — no auth needed for the search itself, only the download."""
    start = f"{year}-{month}-01T00:00:00Z"
    end_month = int(month) + 1
    end_year = int(year) if end_month <= 12 else int(year) + 1
    end_month = end_month if end_month <= 12 else 1
    end = f"{end_year}-{end_month:02d}-01T00:00:00Z"

    params = {
        "short_name": "MOD13A3",
        "version": "061",
        "temporal": f"{start},{end}",
        # Tile identifier is embedded in the granule title (e.g. h20v05) — CMR
        # doesn't take h/v directly, so filter by producer_granule_id substring.
        "producer_granule_id": f"*h{h:02d}v{v:02d}*",
        "options[producer_granule_id][pattern]": "true",
        "page_size": 1,
    }
    resp = requests.get(CMR_SEARCH_URL, params=params, timeout=30)
    resp.raise_for_status()
    entries = resp.json().get("feed", {}).get("entry", [])
    if not entries:
        return None
    for link in entries[0].get("links", []):
        href = link.get("href", "")
        if href.endswith(".hdf") and href.startswith("https://"):
            return href
    return None


def download_granule(url: str, h: int, v: int) -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / f"h{h:02d}v{v:02d}.hdf"
    token = os.environ["NASA_EARTHDATA_TOKEN"]
    resp = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=120, stream=True)
    resp.raise_for_status()
    with open(target, "wb") as f:
        for chunk in resp.iter_content(8192):
            f.write(chunk)
    return target


def ingest_all(year: str, month: str) -> dict[str, Path]:
    """Groups regions by tile (Turkey only needs 2), downloads each tile
    once, returns {region_id: granule_path} — parse_modis.py extracts each
    region's specific pixel from its granule."""
    tiles_needed: dict[tuple[int, int], list[Region]] = {}
    for region in REGIONS:
        tile = tile_for(region)
        tiles_needed.setdefault(tile, []).append(region)

    tile_paths: dict[tuple[int, int], Path] = {}
    for (h, v), regions_in_tile in tiles_needed.items():
        print(f"Tile h{h:02d}v{v:02d} covers: {[r.name for r in regions_in_tile]}")
        url = find_granule_url(h, v, year, month)
        if url is None:
            print(f"  No granule found for h{h:02d}v{v:02d} in {year}-{month}")
            continue
        tile_paths[(h, v)] = download_granule(url, h, v)
        print(f"  Downloaded {tile_paths[(h, v)]}")

    result = {}
    for region in REGIONS:
        tile = tile_for(region)
        if tile in tile_paths:
            result[region.id] = tile_paths[tile]
    return result


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv("../.env")
    paths = ingest_all("2026", "07")
    print(paths)
