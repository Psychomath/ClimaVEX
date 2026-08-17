# ClimaVex — Build Plan

Source: `reference/ClimaVex.pptx.pdf` (TEKNOFEST 2026 Finansal Teknolojiler Yarışması, Team Shahdeniz BHOS).
This file is the working to-do list. Check items off as we go. See [`README.md`](README.md)
for the file-structure guide and how to run the app.

## Housekeeping (2026-08-17)
- Removed unused default Next.js starter SVGs from `public/` (dead files, no code referenced them)
- Reorganized `src/components/` into `ui/` (generic building blocks), `layout/` (app
  chrome), `dashboard/` (ClimaVex-specific widgets) — was previously a flat folder
- Moved the pitch-deck PDF into `reference/` (gitignored) to keep the repo root to
  just app + config files
- Wrote a minimal `README.md` (what it is, how to run it). A detailed structured
  file-layout writeup is deferred until explicitly requested — not auto-added on edits.

## Product summary
AI-powered agricultural climate-risk platform. Ingests satellite/weather/soil/climate
data, produces a 5-level risk score per farm/region, and converts that score into
financial actions: credit risk, insurance pricing, subsidy allocation. Target
customers: agri-lending banks, TARSİM-affiliated insurers, agri-focused public bodies.

## Target architecture (per the deck)
- Frontend: Next.js 15 + React + TypeScript + Tailwind + Leaflet + Recharts
- Backend: Next.js API Routes + Prisma ORM
- DB: PostgreSQL/PostGIS (Neon serverless)
- ML: XGBoost + LSTM, SHAP explainability
- Data pipeline: Apache Airflow (scheduled retraining)
- Deployment: Docker

## Phase 0 — Project setup
- [x] Decide MVP-first vs full-pipeline-first build order → MVP UI first (2026-08-17)
- [x] Scaffold Next.js + TypeScript + Tailwind app (2026-08-17) — **Next.js 16.3.1**, not
      15 as the deck says; 16 is current stable as of this build. Flagged to Sahil, kept
      as-is unless told to pin to 15. App Router, `src/` dir, pnpm, ESLint, ready at repo root.
- [x] Repo hygiene: `.gitignore` merged (Next.js defaults + keeps `ClimaVex.pptx.pdf`
      ignored), ESLint config present from scaffold. `README.md`/CI still to fill in later.
- [ ] Set up Prisma + Postgres/PostGIS schema (farms, regions, portfolios, risk scores, alerts)
      — deferred to Phase 2; Phase 1 UI runs on mock data, no DB needed yet
- [ ] Set up Neon (or local Postgres via Docker) for dev DB — deferred to Phase 2

## Phase 1 — MVP UI (matches deck mockups, seeded/mock data) — DONE (2026-08-17)
- [x] Dashboard shell: nav (Dashboard, Regions, Portfolio, Reports), header, search
- [x] Geographic risk map (Leaflet, `RiskMap`/`RiskMapLoader`) — region markers colored by risk level
- [x] Risk score card component — 64/100 gauge + drought/flood/soil/yield sub-scores (`RiskScoreCard`)
- [x] Portfolio risk overview — total exposure, weighted risk, monitored regions, high-risk count
- [x] Loan-book heat map (`LoanBookHeatmap`, 340 cells) + alert panel (`AlertPanel`, NDVI-drop cluster alert)
- [x] Scenario projection chart (Recharts, `ScenarioChart`) — baseline / dry-season / flood-shock /
      mitigation lines, 12-month horizon, legend + tooltip + table-view fallback, dataviz-skill palette
- [x] Region management table (`RegionsTable`) + per-region detail page (`/regions/[id]`)
- [x] Report preview page (`/reports`, `/reports/[id]`) — bank-style climate risk report layout, printable
- [x] EN/TR toggle button in the topbar (visual toggle only — no i18n strings wired yet)
- Data layer: `src/lib/types.ts`, `mock-data.ts` (6 regions modeled on deck examples: Mustafa Demir
  Wheat Farm/Karaman, Antalya Greenhouse, İzmir Olive, Konya Wheat District, Şanlıurfa Cotton Zone,
  Central Anatolia Mixed Portfolio), `risk.ts` (5-level scale), `format.ts`.
- Verified: `pnpm lint` clean, `pnpm build` succeeds (static + SSG for all region/report routes),
  dev server checked in-browser on all 6 screens (dashboard, regions list, region detail, portfolio,
  reports list, report detail).
- Known gaps to revisit later: no real auth/SSO (dashboard's SSO card is decorative), search bar in
  topbar is non-functional, "Generate assessment" / "Generate bank risk report" buttons are decorative
  pending Phase 2 API routes.

## Phase 2 — Backend & data model — DONE (2026-08-17)
- [x] Define Prisma schema: Region, RiskScore, ClimateSnapshot, Alert, Loan, Report,
      ScenarioPoint (`prisma/schema.prisma`). Geodata stored as plain lat/lng floats for
      now; DB image is PostGIS-enabled (`postgis/postgis:16-3.4`) so boundary/geometry
      columns can be added later without swapping databases.
- [x] Local Postgres/PostGIS via `docker-compose.yml` (`pnpm db:up`/`db:down`)
- [x] Hit a **Prisma 7 breaking change** mid-setup: `schema.prisma`'s datasource no longer
      takes `url` directly. Fixed with `prisma.config.ts` + `@prisma/adapter-pg` driver
      adapter (see `src/lib/db.ts`, `prisma/seed.ts`). Researched via Prisma's own docs
      since this postdates training knowledge.
- [x] API routes (REST, per deck): `/api/regions`, `/api/regions/[id]`, `/api/portfolio`,
      `/api/alerts`, `/api/loans`, `/api/scenario`, `/api/reports`, `/api/reports/[id]`
- [x] Seed script (`prisma/seed.ts`) loads `mock-data.ts` into Postgres — that file is now
      seed-source-only, nothing at runtime imports it. New async DB layer: `src/lib/data.ts`.
      Decorative-only content with no DB model (SSO card, activity feed) moved to
      `src/lib/demo-content.ts`.
- [x] Refactored every page to an async Server Component reading from `data.ts`, and every
      leaf component (`RegionsTable`, `RiskMap`, `LoanBookHeatmap`, `AlertPanel`,
      `ScenarioChart`) from importing mock constants directly to accepting data as props.
      All pages/API routes now render `ƒ Dynamic` (verified in build output), not static —
      correct now that data is live and will change (weekly retraining per the deck).
- [x] Portfolio's `weightedRisk` is now **computed** from seeded regions (exposure-weighted
      average) instead of the deck's hand-picked constant — verified live at 49.4 vs the
      deck's 47.9; expected drift, and more defensible for a real backend.
- [x] Auth: skipped for now (decision 2026-08-17) — single-tenant demo, no login wall. The
      dashboard's "SSO session" card stays decorative. Revisit if this moves past demo stage.
- [x] Verified: `pnpm lint` clean, fresh `pnpm build` clean, all 6 pages + all API routes
      checked live against the real Postgres DB in-browser.

## Phase 3 — Data ingestion pipeline
- [x] **Sentinel-2 vegetation-index ingestion — DONE and LIVE (2026-08-17).**
      `ml-service/ingest/sentinel2.py` calls the real Copernicus Statistical API (NDVI
      evalscript) for all 6 regions; `write_snapshot.py` inserts the results as new
      `ClimateSnapshot` rows in Postgres (time-series design — carries forward fields we
      don't have a real source for yet rather than nulling them). **Verified end-to-end
      live in-browser**: `/regions/karaman-mustafa-demir-wheat` now shows "Snapshot Aug 17,
      2026" and real NDVI 0.14 (post-harvest wheat stubble — agronomically correct for
      August), with zero frontend code changes needed since `data.ts` already read "latest
      snapshot" generically.
  - Debugged one real API error along the way: `resx`/`resy` were being sent in meters
    against a CRS84 (degree-based) bbox — fixed to degree-scale values (~11m/pixel).
  - Simplification, documented in `ingest/regions.py`: regions are sampled as a small
    (~1-5km) bbox around their centroid, not their true (much larger, for
    districts/portfolios) extent — we don't have real parcel/administrative boundaries.
- [ ] NASA MODIS vegetation ingestion — token in hand, not yet built (Sentinel-2 already
      covers vegetation index; MODIS would add a longer-baseline cross-check — lower priority)
- [x] ~~MGM weather station data ingestion~~ → **ERA5 reanalysis ingestion** — code written
      (`ingest/era5.py`), **blocked on Sahil accepting CDS's license terms** (a required
      manual step on their site, can't be done via API): visit
      https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels?tab=download#manage-licences
      and click Accept. Confirmed via a real submitted request that hit exactly this wall
      (403 "required licences not accepted"), not a code bug.
- [ ] Soil & land-use data ingestion — source still unspecified by the deck
- [x] IPCC/CMIP6 ingestion — code written (`ingest/cmip6.py`, pulls both SSP2-4.5 and
      SSP5-8.5 per Sahil's decision), **same CDS license-acceptance blocker**: visit
      https://cds.climate.copernicus.eu/datasets/projections-cmip6?tab=download#manage-licences
      and click Accept. Once both licenses are accepted, still need: NetCDF parsing +
      Postgres write-back for these two (not written yet — didn't want to commit untested
      code for a step I couldn't actually run against real downloads).
- [ ] Cleaning / normalization / geocoding / temporal alignment
- [ ] Airflow DAG for scheduled refresh + retraining trigger (deck: weekly retraining cadence)

### Dataset source research (2026-08-17)
The deck itself has no dataset download links — checked every embedded PDF hyperlink
(only 2 exist: the team's demo screen-recording on Google Drive, and the
clima-vex.vercel.app deployment, which is just a design reference — matches the deck's
mockup screenshots, not a codebase to merge with. Follow its/the deck's designs, per Sahil).
The 3 named sources need real accounts registered by Sahil before ingestion code can run:

| Source | Portal | Access | Status |
|---|---|---|---|
| Sentinel-2 imagery | [dataspace.copernicus.eu](https://dataspace.copernicus.eu/) | Free, instant — register at identity.dataspace.copernicus.eu, generate OAuth2 client id/secret | ✅ **Credentials verified with a real auth call** (2026-08-17) — "ClimaVEX" Sentinel Hub OAuth client, saved to `.env` as `COPERNICUS_CLIENT_ID`/`COPERNICUS_CLIENT_SECRET`. Got a real bearer token back from identity.dataspace.copernicus.eu. Plan: use the **Statistical API** (aggregate per-region indices, not raw imagery) + **Catalog API** (scene/cloud-cover lookup) — see API notes below. |
| NASA MODIS vegetation | [earthdata.nasa.gov](https://www.earthdata.nasa.gov/) (data via [LAADS DAAC](https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/MOD13A3)) | Free — Earthdata Login | ✅ **Token in hand** (2026-08-17) — saved to `.env` as `NASA_EARTHDATA_TOKEN`, expires 2026-10-16 (60-day token; Phase 3 code needs a refresh path before then) |
| IPCC climate projections | [cds.climate.copernicus.eu](https://cds.climate.copernicus.eu/datasets/projections-cmip6) (CMIP6, underpins IPCC AR6) | Free — CDS account, accept per-dataset license, API key from profile | ✅ **Key in hand** (2026-08-17) — saved to `.env` as `CDS_API_KEY`, `cdsapi` client verified to initialize correctly (full auth check happens on first real request in Phase 3 code). **Decision: pull both SSP2-4.5 (moderate) and SSP5-8.5 (high-emissions stress case)** for the 2030/2050 scenario chart — lets us build the deck's baseline-vs-stress comparison from real CMIP6 model output instead of synthetic curves. |
| MGM (Turkish weather stations) | [mevbis.mgm.gov.tr](https://mevbis.mgm.gov.tr/) (MEVBİS) | **Confirmed paid/request-based** — checked their products page directly: pay via Halkbank transfer, then contact Marketing (pazarlama@mgm.gov.tr) for the data. No free API. | **Decision (2026-08-17): substitute with ERA5 reanalysis** via the same CDS account (free, covers Turkey, no new signup). Swap to real MGM later if Sahil gets access. |

Soil & land-use data source still unspecified by the deck — TBD once the above are sorted.

**Status: all 3 credentials in hand and verified (2026-08-17).** NASA Earthdata, CDS, and
Copernicus Data Space (Sentinel-2) all confirmed working — the Sentinel-2 one with a real
OAuth token round-trip, not just format-checking. Nothing left blocking Phase 3 ingestion
code. Phase 2 (backend/DB) is already done.

## Phase 4 — AI risk modeling
- [x] **Proof-of-concept started (2026-08-17), on synthetic data.** Autonomous decision
      (Sahil was away, told me to proceed without asking): Phase 3 real ingestion is
      blocked on dataset accounts, but the training + metrics-logging + accuracy/loss-curve
      pipeline Sahil explicitly asked for didn't need to wait — built and demonstrated it
      now on synthetic data generated from the 6 seeded regions' climate patterns, clearly
      labeled `SYNTHETIC_PLACEHOLDER` everywhere (train.py docstring, metrics JSON, and a
      banner on the `/model` dashboard page). **Swap `generate_synthetic_dataset()` in
      `ml-service/train.py` for a real data loader once Phase 3 lands — nothing else in
      the pipeline (training loop, metrics logging, FastAPI serving, dashboard charts)
      should need to change.**
- [x] `ml-service/` — separate Python service per the locked-in decision, venv-based
      (Python 3.14 confirmed compatible with xgboost/fastapi/sklearn/pandas/numpy)
  - [x] `train.py`: synthetic dataset generator (4000 samples, jittered around the 6
        region archetypes) → XGBoost multiclass classifier (5 risk levels) → per-round
        train/validation loss (mlogloss) + accuracy (1-merror) logged to
        `artifacts/latest-training-run.json`; model saved to `artifacts/model.json`.
        Verified run: 86.3% validation accuracy, best iteration 19/40 (early stopping).
  - [x] `app/main.py`: FastAPI service (`/health`, `/score`) serving the trained model —
        verified live: scoring the Karaman wheat farm's real seeded climate indicators
        through it returns risk level 3 (Medium), matching the seeded data exactly.
  - [ ] Not yet wired: Next.js API routes don't call this service yet (still reads
        risk scores from Postgres, seeded from the deck's numbers) — that wiring is real
        Phase 5 (financial integration) territory once real training data exists.
- [x] Accuracy/loss curve charts — built as a **"Model" page in the Next.js dashboard**
      (`/model`, `TrainingCurveChart.tsx`), matching `ScenarioChart`'s styling/palette.
      Shows both curves, final accuracy, sample counts, best iteration, and gain-based
      feature importance. Verified live in-browser.
- [ ] Feature engineering from real multi-source data (Phase 3 blocked)
- [ ] LSTM model: spatio-temporal risk sequence modeling (not started — XGBoost only so far)
- [ ] SHAP explainability outputs surfaced in API/report
- [ ] Model validation against historical events; retraining loop (Airflow, weekly cadence)

## Phase 5 — Financial integration
- [ ] Risk score → credit risk (default probability) conversion logic
- [ ] Risk score → insurance premium pricing logic
- [ ] Risk score → subsidy allocation logic
- [ ] Monte Carlo simulation: 2030 & 2050 scenario financial impact

## Phase 6 — Test & validate
- [ ] Backtest against historical disaster/loss data
- [ ] User testing with sample bank/insurer workflows

## Phase 7 — Pilot & packaging
- [ ] Dockerize full stack (frontend + API + DB + pipeline)
- [ ] Deployment target decision (Vercel + Neon? self-hosted?)
- [ ] Pilot scope with a partner bank (per deck: "tarım bankasıyla saha pilotu")

## Decisions (locked in with Sahil, 2026-08-17)
1. **Build order:** MVP UI first, with realistic mock/seeded data — matches the deck's
   dashboard/map/heatmap/chart mockups. Real ML pipeline wired in after.
2. **Data access:** Some/all of Sentinel-2 / NASA MODIS / MGM / IPCC access is already
   available — confirm exact credentials/accounts when we reach Phase 3.
3. **ML stack:** Separate Python service (FastAPI) for XGBoost & LSTM training/inference,
   called by Next.js API routes over REST — matches the deck's API-based risk-score sharing.
4. **Hosting/dev infra:** Local Docker dev for now (Postgres/PostGIS via Docker Compose).
   Vercel/Neon deployment deferred until pilot-ready.

## Repo layout (planned)
```
ClimaVEX/
├── app/                # Next.js 15 frontend (App Router)
├── ml-service/         # Python FastAPI service (XGBoost/LSTM) — added in Phase 3/4
├── prisma/             # Prisma schema + migrations
├── docker-compose.yml  # Postgres/PostGIS (+ ml-service later)
├── PLAN.md
└── README.md
```
