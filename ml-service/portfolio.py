"""Assembles the loan portfolio the financial layer runs on: exposure from
Postgres, climate risk from the historical panel.

Kept separate from finance.py on purpose. finance.py is pure functions over
arrays with no I/O, so it can be reasoned about and tested without a database;
this module is the only place that knows where the numbers physically live.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from finance import LOSS_EVENT_RISK_LEVEL, RegionExposure, credibility_weighted_rates
from ingest.write_snapshot import get_connection


def loss_year_rates(panel: pd.DataFrame) -> dict[str, float]:
    """Fraction of each region's observed years containing at least one month at
    LOSS_EVENT_RISK_LEVEL.

    Partial years at the edges of the record are kept. Dropping them would be
    defensible too, but with only 8-9 years per region it costs more precision
    than the bias it removes -- and a partial year can only ever UNDER-count
    events, so the estimate errs toward cheaper premiums rather than dearer.
    """
    flags = (
        panel.assign(is_loss_month=panel.risk_level >= LOSS_EVENT_RISK_LEVEL)
        .groupby(["region_id", "year"])["is_loss_month"]
        .any()
        .reset_index()
    )
    return flags.groupby("region_id")["is_loss_month"].mean().to_dict()


def load_portfolio(panel: pd.DataFrame) -> list[RegionExposure]:
    """The 6 monitored regions with their current exposure and risk.

    Risk score comes from the region's most recent panel month, which is the
    same value the dashboard shows -- the financial layer and the UI must never
    disagree about how risky a region currently is.
    """
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT id, name, "exposureTry", "loansCount" FROM regions ORDER BY name')
            rows = cursor.fetchall()
    finally:
        connection.close()

    latest = panel.sort_values("date").groupby("region_id").tail(1).set_index("region_id")

    # Raw per-region experience, then credibility-shrunk toward the rate across
    # ALL 18 panel regions -- including the 12 training-only ones, which is the
    # whole reason they are worth carrying: they triple the evidence behind the
    # complement of credibility without appearing anywhere in the product.
    raw_rates = loss_year_rates(panel)
    years_by_region = panel.groupby("region_id")["year"].nunique().to_dict()
    portfolio_rate = float(np.mean(list(raw_rates.values())))

    region_ids = [row[0] for row in rows if row[0] in latest.index]
    shrunk = credibility_weighted_rates(
        np.array([raw_rates.get(r, 0.0) for r in region_ids]),
        np.array([years_by_region.get(r, 0) for r in region_ids]),
        portfolio_rate,
    )
    rates = dict(zip(region_ids, shrunk))

    portfolio = []
    for region_id, name, exposure, loans in rows:
        if region_id not in latest.index:
            continue
        portfolio.append(
            RegionExposure(
                region_id=region_id,
                name=name,
                exposure_try=float(exposure),
                loans_count=int(loans),
                risk_score=float(latest.loc[region_id, "risk_score"]),
                loss_year_rate=float(rates.get(region_id, 0.0)),
            )
        )
    return portfolio


def as_arrays(portfolio: list[RegionExposure]) -> dict[str, np.ndarray]:
    return {
        "exposures": np.array([r.exposure_try for r in portfolio], dtype=float),
        "risk_scores": np.array([r.risk_score for r in portfolio], dtype=float),
        "loss_year_rates": np.array([r.loss_year_rate for r in portfolio], dtype=float),
        "loans": np.array([r.loans_count for r in portfolio], dtype=float),
    }
