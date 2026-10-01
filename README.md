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
- **The ML model forecasts next month's root-zone (7–28 cm) soil-moisture
  anomaly** — agricultural drought early warning — with exact TreeSHAP
  explanations per prediction. On a held-out year it beats the seasonal normal
  by R² +0.22 (correlation 0.46) and "next month = this month" by +0.27, and
  keeps some skill two months out.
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

## Running it — first time, from a fresh clone

Needs: [pnpm](https://pnpm.io) (pinned to `10.30.3` via `packageManager` in
`package.json` — corepack will pick that up automatically) and Docker Desktop.
Real API credentials are only needed if you plan to re-run data ingestion —
skip that section to just run the app against what's already committed.

```bash
cp .env.example .env      # DATABASE_URL default already matches docker-compose
docker compose up -d db   # starts local Postgres — the app reads from it
pnpm install               # first time only

pnpm db:migrate            # creates the schema — REQUIRED, Postgres starts empty
pnpm db:seed                # loads mock portfolio/loan data the dashboard needs

pnpm dev                   # start the dev server → http://localhost:3000
```

**Two pages work immediately without any of the above database setup**:
`/financial` and `/model` read JSON files already committed under
`ml-service/artifacts/` — good pages to check first if you just want to see
real output fast. Dashboard, `/regions/[id]`, `/portfolio` and `/reports` need
the migrate+seed steps above, since they query Postgres.

Other scripts: `pnpm build` (production build), `pnpm start` (run a built
app), `pnpm lint` (ESLint), `pnpm db:studio` (browse the DB in a GUI),
`pnpm db:reset` (wipe and reapply migrations + seed — useful if the DB gets
into a bad state).

**The drought-forecast card** on region pages needs the ML service running.
Easiest path, no Python setup needed:

```bash
docker compose up -d ml-api   # builds + runs ml-service/Dockerfile, serves :8001
```

(Manual alternative for active ml-service development, with hot-reload:
`cd ml-service && .venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001`
— needs `pip install -r requirements-serve.txt` into a venv first. On
macOS/Linux the interpreter is `.venv/bin/python`, and macOS additionally needs
`brew install libomp` for XGBoost. `.venv/bin/python test_api.py` smoke-checks
every endpoint against the committed artifacts.)

The same service is the integration point for the separate ClimaVex
digital-twin web app, which cannot read `ml-service/artifacts/` off disk:
`/regions`, `/history/{id}` and `/projections/{id}` expose over REST what this
repo's own pages read from files, alongside `/index/{id}` and `/forecast/{id}`.

Everything else degrades gracefully without the ML service running. To
rebuild the dataset and retrain from scratch (needs the four API credentials
in `.env` — see the comments in `.env.example` for where to get each one),
see the Phase 4/5 runbook in `PLAN.md`. The Airflow scheduler (`docker compose
up -d airflow`) runs that same chain weekly once credentials are in place.

## File layout

Two halves that talk over REST, not a shared codebase:

- **`src/`** — the Next.js app a user opens. Pages live in
  `src/app/(dashboard)/` (portfolio, regions/[id], model, financial,
  reports/[id]), API routes in `src/app/api/`. `src/lib/ml.ts` is the one
  place that knows how to read `ml-service/artifacts/*.json` — every other
  frontend file goes through it rather than the file paths directly.
- **`ml-service/`** — Python: fetches the data, trains the models, computes
  the financial layer. `ingest/` has one file per data source (`sentinel2.py`,
  `era5.py`, `cmip6.py`, `soil_properties.py`, …); the numbered pipeline
  (`build_history.py` → `dataset.py` → `train_xgb.py` → … → `simulate.py`)
  lives at the top level and writes everything the app reads into
  `artifacts/`. `experiments/` holds scripts that aren't part of any
  pipeline but are evidence for a design decision — read one before assuming
  its conclusion is wrong.

**Full breakdown, including what every `ingest/` and `experiments/` file
does, the artifact-file table (who writes each JSON, who reads it), and the
exact run order** — see [`PLAN.md`'s "Repo layout" section](PLAN.md#repo-layout).
This file stays short on purpose; PLAN.md is where the detail — and the
reasoning behind it — lives.
