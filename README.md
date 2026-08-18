# ClimaVex

AI-powered agricultural climate-risk platform — TEKNOFEST 2026 Financial
Technologies Competition, Team **Shahdeniz BHOS** (Team ID 882250).

Turns satellite, weather, and soil data into a 5-level risk score that banks,
insurers, and public agencies can plug directly into credit, insurance
pricing, and subsidy decisions. See [`PLAN.md`](PLAN.md) for the full build
roadmap and what's done vs. still open.

Status: Phases 0–5 done. Real Postgres backend (Prisma), live
Sentinel-2/ERA5/MODIS/CMIP6 ingestion, a scheduled Airflow pipeline, the
risk-modelling layer and the financial layer are all built and verified
working. Phase 6 (test & validate) is next — see `PLAN.md` per phase.

## How the risk numbers are produced

Three things, deliberately kept separate, because they carry different confidence:

- **The risk score is a measurement, not a prediction.** A multi-hazard
  climate-stress index computed arithmetically from real Sentinel-2 NDVI and
  ERA5 reanalysis, scored against each region's own climatology. No model in
  the path, fully auditable. Built from 18 Turkish regions × 8.5 years.
- **The ML model forecasts next month's soil-moisture anomaly** — agricultural
  drought early warning — with exact TreeSHAP explanations per prediction. It
  beats a persistence baseline by R² +0.39 on a held-out year.
- **The financial layer is anchored, not fitted.** There are no observed
  defaults or claims for this portfolio, so published statistics set the
  *level* (agricultural NPL, TARSİM subsidy rates) and the climate index only
  sets the *distribution across regions*. Every unanchored parameter is named,
  listed on the page, and swept in a sensitivity table that includes a null
  model where climate changes nothing.

It does *not* forecast the risk score. That was built first and measured to
have no useful skill, because heat and rainfall anomalies carry almost no
month-to-month memory. `ml-service/experiments/forecast_skill.py` reproduces
the evidence; `PLAN.md` Phase 4 explains the reasoning.

2030 and 2050 projections come from real CMIP6 output, bias-corrected against
the observed record with the delta-change method — raw model absolutes carry a
+4 °C local warm bias and are unusable directly.

## Running it

```bash
docker compose up -d db   # starts local Postgres — required, the app reads from it
pnpm install               # first time only
pnpm dev                   # start the dev server → http://localhost:3000
```

Other scripts: `pnpm build` (production build), `pnpm start` (run a built
app), `pnpm lint` (ESLint), `pnpm db:studio` (browse the DB), `pnpm db:seed`
(reload seed data).

The drought-forecast card on region pages needs the ML service running:

```bash
cd ml-service && .venv/Scripts/python.exe -m uvicorn app.main:app --port 8001
```

Everything else degrades gracefully without it. To rebuild the dataset and
retrain from scratch, see the Phase 4 runbook in `PLAN.md`. The Airflow
scheduler (`airflow/`, `docker compose up -d airflow`) runs that same chain
weekly.

A detailed, structured breakdown of the file layout will go here once we
write it together — not yet.
