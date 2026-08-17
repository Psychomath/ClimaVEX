"""Real Sentinel-2 NDVI ingestion via the Copernicus Data Space Ecosystem's
Statistical API — returns aggregate vegetation-index statistics for a small
area directly, without us downloading/processing raw imagery.

Auth: OAuth2 client-credentials flow against identity.dataspace.copernicus.eu,
using COPERNICUS_CLIENT_ID / COPERNICUS_CLIENT_SECRET from .env.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import requests

from .regions import REGIONS, Region, bbox

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"

# Standard NDVI evalscript for the Statistical API: outputs a single "default"
# band the API then computes mean/min/max/stDev over for us.
NDVI_EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B04", "B08", "dataMask"] }],
    output: [
      { id: "default", bands: 1 },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(samples) {
  let ndvi = (samples.B08 - samples.B04) / (samples.B08 + samples.B04 + 1e-6);
  return { default: [ndvi], dataMask: [samples.dataMask] };
}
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
