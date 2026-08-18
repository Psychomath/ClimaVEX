"""Real Sentinel-2 NDVI ingestion via the Copernicus Data Space Ecosystem's
Statistical API — returns aggregate vegetation-index statistics for a small
area directly, without us downloading/processing raw imagery.

Auth: OAuth2 client-credentials flow against identity.dataspace.copernicus.eu,
using COPERNICUS_CLIENT_ID / COPERNICUS_CLIENT_SECRET from .env.

PER-PIXEL CLOUD MASKING (added 2026-08-18). PLAN.md's Phase 4 known limits
flagged NDVI anomalies as noise-dominated, attributing it to "cloud
contamination, varying usable-scene counts". The evalscript's ONLY defence
against cloud was `maxCloudCoverage: 40` in the request filter, which is a
SCENE-level threshold — it decides whether to admit a whole Sentinel-2 tile,
not whether any given pixel inside our (small, ~1-10 sq km) region box is
itself cloud, cloud-shadow, or snow. A tile can pass "under 40% cloud" while
the specific pixels covering a farm happen to sit under the cloudy 40%, and
the Statistical API's mean would then average real vegetation reflectance
together with cloud-top reflectance for that scene.

The standard fix is per-pixel masking with Sentinel-2 L2A's Scene
Classification Layer (SCL), included in the atmospheric correction every L2A
product already carries — this needs no extra download or new data source,
only reading a band this pipeline wasn't asking for. Pixels are excluded from
the mean by zeroing their `dataMask`, the same mechanism already used to
exclude pixels outside the region.

A live probe of one region/month (İzmir, Jan 2023) turned up something more
specific than generic "cloud contamination": SCL values in this small box
ranged 2-6, i.e. WATER (6) pixels are present and being averaged into what is
meant to be a vegetation index, and the region's raw NDVI touches -0.99 --
water's spectral signature, not cloud, not crop stress, and not something a
scene-level cloud filter could ever catch. A small (~1-10 sq km) box drawing a
reservoir edge or irrigation channel into an "olive farm" NDVI mean explains
the noise PLAN.md flagged better than cloud alone does.

Kept: vegetation (4), bare soil (5) -- a fallow field between crop cycles is
real signal, not contamination -- and unclassified (7). Excluded: no-data (0),
saturated/defective (1), dark area (2, ambiguous with shadow), cloud shadow
(3), water (6), cloud medium/high probability (8/9), cirrus (10), snow/ice
(11). This is the standard mask for agricultural NDVI monitoring, not a
project-specific invention.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import requests

from .regions import REGIONS, Region, bbox

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"

# SCL (Sen2Cor Scene Classification Layer) codes excluded from the NDVI mean.
# Kept: 4 vegetation, 5 bare soil, 7 unclassified. Everything else is either
# not vegetation (2 dark area/shadow-ambiguous, 6 water) or not usable
# (0 no data, 1 saturated, 3 cloud shadow, 8/9 cloud, 10 cirrus, 11 snow/ice).
SCL_EXCLUDED = {0, 1, 2, 3, 6, 8, 9, 10, 11}

# NDVI evalscript for the Statistical API: outputs a single "default" band the
# API then computes mean/min/max/stDev over for us, restricted to pixels this
# evalscript doesn't mask out via dataMask.
NDVI_EVALSCRIPT = f"""
//VERSION=3
function setup() {{
  return {{
    input: [{{ bands: ["B04", "B08", "SCL", "dataMask"] }}],
    output: [
      {{ id: "default", bands: 1 }},
      {{ id: "dataMask", bands: 1 }}
    ]
  }};
}}
function evaluatePixel(samples) {{
  let ndvi = (samples.B08 - samples.B04) / (samples.B08 + samples.B04 + 1e-6);
  // Plain array + indexOf rather than Set/.has() -- kept to the conservative
  // JS subset the Sentinel Hub evalscript runtime is documented to support.
  let excludedScl = [{",".join(str(c) for c in sorted(SCL_EXCLUDED))}];
  let cloudFree = excludedScl.indexOf(samples.SCL) === -1 ? 1 : 0;
  return {{ default: [ndvi], dataMask: [samples.dataMask * cloudFree] }};
}}
"""


def get_access_token() -> str:
    client_id = os.environ["COPERNICUS_CLIENT_ID"]
    client_secret = os.environ["COPERNICUS_CLIENT_SECRET"]
    resp = requests.post(
        TOKEN_URL,
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def get_ndvi_stats(region: Region, token: str, days_back: int = 30) -> dict:
    """Returns the Statistical API's aggregate NDVI stats for a region over
    the last `days_back` days, or raises on request failure."""
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days_back)
    min_lng, min_lat, max_lng, max_lat = bbox(region)

    body = {
        "input": {
            "bounds": {
                "bbox": [min_lng, min_lat, max_lng, max_lat],
                "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"},
            },
            "data": [
                {
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
                        "maxCloudCoverage": 40,
                    },
                }
            ],
        },
        "aggregation": {
            "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
            "aggregationInterval": {"of": f"P{days_back}D"},
            "evalscript": NDVI_EVALSCRIPT,
            # Bounds are in CRS84 (lon/lat degrees), so resolution must be in
            # degrees too, not meters — ~0.0001 deg ≈ 11m at the equator.
            "resx": 0.0001,
            "resy": 0.0001,
        },
        "calculations": {"default": {}},
    }

    resp = requests.post(
        STATS_URL,
        json=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def get_ndvi_history(region: Region, token: str, start: date, end: date, interval: str = "P1M") -> dict:
    """Like get_ndvi_stats, but returns MULTIPLE time-bucketed results in one
    request — e.g. interval="P1M" over a full year returns 12 monthly
    aggregates in a single API call, instead of 12 separate requests.
    Used for building a historical training dataset, not live snapshots."""
    min_lng, min_lat, max_lng, max_lat = bbox(region)

    body = {
        "input": {
            "bounds": {
                "bbox": [min_lng, min_lat, max_lng, max_lat],
                "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"},
            },
            "data": [
                {
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
                        "maxCloudCoverage": 40,
                    },
                }
            ],
        },
        "aggregation": {
            "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
            "aggregationInterval": {"of": interval},
            "evalscript": NDVI_EVALSCRIPT,
            "resx": 0.0001,
            "resy": 0.0001,
        },
        "calculations": {"default": {}},
    }

    resp = requests.post(
        STATS_URL,
        json=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()


def ingest_all(days_back: int = 30) -> dict[str, dict]:
    token = get_access_token()
    results = {}
    for region in REGIONS:
        try:
            results[region.id] = get_ndvi_stats(region, token, days_back=days_back)
        except requests.HTTPError as e:
            results[region.id] = {"error": str(e), "body": e.response.text if e.response is not None else None}
    return results


if __name__ == "__main__":
    import json

    from dotenv import load_dotenv

    load_dotenv("../.env")
    print(json.dumps(ingest_all(), indent=2))
