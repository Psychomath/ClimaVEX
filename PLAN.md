# ClimaVex — Build Plan

Source: `reference/ClimaVex.pptx.pdf` (TEKNOFEST 2026 Finansal Teknolojiler Yarışması, Team Shahdeniz BHOS).
This file is the working to-do list. Check items off as we go. See [`README.md`](README.md)
for the file-structure guide and how to run the app.

## START HERE (read this first, in a new session)

**Status as of 2026-08-18 (end of session)**: Phases 0–5 fully done. Phase 6 as far as
it can go without real loss data. Phase 7's AI-engineering slice (containerizing
`ml-service` + Airflow) done and verified; the rest of Phase 7 is not this role's job
(see the Phase 6 scope note). Full detail for every phase is below this section — read
that before doing new work, don't just skim this summary.

| Phase | Status |
|---|---|
| 0 — Project setup | ✅ Done |
| 1 — MVP UI | ✅ Done |
| 2 — Backend & data model | ✅ Done |
| 3 — Data ingestion (Sentinel-2, ERA5, MODIS, CMIP6, Airflow) | ✅ Done |
| 4 — AI risk modeling | ✅ Done — 18 regions × 8.5 years of real data, deterministic risk index wired into the live app, XGBoost + LSTM drought forecast with SHAP, event backtest, weekly retraining DAG. NDVI cloud/water masking fixed and measured 2026-08-18. Per-region SoilGrids soil normalization (2026-08-19) found to be a bug and **reverted 2026-09-28** — see "Soil-normalization bug" below. Forecast target moved to the **root zone (7–28 cm)** 2026-09-28 — see "Root-zone forecast target" below: XGBoost R² vs climatology +0.215 (was +0.102), vs persistence +0.267, correlation +0.458. Event backtest 16/37 (43%), p=0.0001. |
| 5 — Financial integration | ✅ Done — CMIP6 4-model ensemble wired, PD/premium/subsidy anchored to published statistics, correlated Monte Carlo, all surfaced in the app, artifacts current as of the soil-fix rebuild |
| 6 — Test & validate | 🟨 As far as it goes without real loss data — event backtest carries a permutation skill test (p=0.0001), scenario-path bug found and fixed, 4-model ensemble fixed the 2030 ordering, variance-change measured/bounded. Loss backtest genuinely BLOCKED (no data exists, not an engineering gap) |
| 7 — Pilot & packaging | 🟨 AI-engineering slice done — `ml-service` + Airflow DAG dockerized, real bugs fixed (see below) and verified with a clean `--no-cache` build + import smoke test. Deployment-target decision and pilot scope are not this role's job — see scope note in Phase 6 |

**Two real, verified bugs found and fixed in Phase 7's Docker build (2026-08-18), not
just written — confirmed via a clean `--no-cache` rebuild plus an import/file-presence
smoke test inside the built container:**
1. `airflow/Dockerfile` copied only `ml-service/ingest/` into the image. The weekly
   retraining DAG's BashOperators run `build_history.py`, `train_xgb.py`, `train_lstm.py`,
   `validate_events.py`, `backfill_db.py`, `scenarios.py`, `finance_report.py`,
   `simulate.py` — every one a root-level script, none of which existed in the built
   image. `/score` and `/forecast` would have worked fine; the DAG would have failed
   instantly. Fixed with a glob (`ml-service/*.py`) so a new root-level script doesn't
   silently repeat this.
2. `requirements.txt` was missing `torch` and `shap` even though Phase 4 added both
   months ago (`train_lstm.py` imports torch, `train_xgb.py` imports shap). A fresh
   `pip install -r requirements.txt` — exactly what the Dockerfile does — built a working
   service that would fail the moment retraining ran inside it. Also pinned `torch`'s
   exact `+cpu` local version identifier, not just `2.13.0` — an unqualified pin can be
   satisfied by PyPI's default CUDA build across two indexes, which is not something to
   leave to chance for a multi-GB image-size difference.

**Root-zone forecast target (2026-09-28).** The deployed forecast predicted the
0-7cm surface layer, whose skill vs climatology was small (+0.10 on test, none at 2
months) for a physical reason: 0-7cm answers to next month's rain. New:
`ingest/era5_soil_layers.py` pulls raw ERA5 swvl1/2/3 (m³/m³, no rescale, no clamp —
same product and boxes as `era5_monthly.json`, and it refuses to write unless its layer
1 reproduces that file; max diff 0.05 points over 1854 region-months).
`experiments/root_zone_target.py` compared 4 targets with a selection rule fixed before
any result: pick on the validation year by skill vs climatology (persistence must also
be beaten), score the test year once. Lag-1 memory: surface +0.31, root zone +0.52.

| Test year | 0-7cm (old) | 7-28cm root zone (deployed) |
|---|---|---|
| R² vs climatology | +0.105 | **+0.215** |
| correlation | +0.315 | **+0.458** |
| R² vs persistence | +0.399 | +0.267 |
| at 2 months, vs climatology | none | +0.072 |

Expanding-window CV agrees (mean vs climatology +0.235, every fold positive), so it is
not a lucky test year. Skill vs persistence falls because persistence is a much better
forecast of a slower variable, not because the model got worse. The LSTM now scores
+0.330 vs persistence on test (+0.063 over XGBoost), but XGBoost stays deployed: that
decision was made before seeing the test result, switching on a test score would leak
it into model selection, and the LSTM's hyperparameters were searched on the old target.
Revisit on the next validation cycle. The risk index is untouched (it still uses
`soil_moisture_pct`; every pre-existing panel column is identical). `build_history.py`
now also runs the soil-layer fetch, so the weekly DAG keeps it current.

**Soil-normalization bug, found and reverted 2026-09-28.** The 2026-08-19 "real
per-region soil normalization" (SoilGrids + Saxton-Rawls) was wrong, and its reported
improvement was an artefact. Saxton-Rawls wilting points from a 250m SoilGrids point
(0.19-0.28 m³/m³) are on a different scale from ERA5's swvl1, which is H-TESSEL model
state over a ~31km cell with ECMWF's own soil texture. The pairing clamped **43% of all
region-months to exactly 0% soil moisture** (7% under the flat constant) — Ordu and
Samsun, the wettest regions in the set, read 0% in all 103 months — and produced
test-year z_soil anomalies up to **19.9σ** against a training max of 2.4σ. The
"+0.437 vs persistence" came from the persistence baseline degrading faster than the
model: correlation actually fell 0.30 → 0.19 and skill vs climatology +0.09 → +0.05.
Fix: `USE_SOILGRIDS_PROFILES = False` in `ingest/soil_properties.py` (flat constant for
every region, the last validated behaviour), ERA5 history restored from `7062f61^` —
verified as the genuine flat-constant output (temp/rain identical for all 18 regions,
soil identical for the 5 never-SoilGrids regions, and the 13 others agree to ≤0.07
points after inverting the normalization) — and the full Phase 4+5 runbook re-run. The
rebuilt `training_panel.csv` is byte-identical to the pre-bug panel, and
scenario/finance/Monte Carlo/event artifacts are identical to `ce44c24` apart from
timestamps. XGBoost is +0.398 vs persistence (+0.390 before; newer xgboost 3.4.1).
A consistent per-region scale needs ERA5's own soil type (`slt`) with H-TESSEL's
per-texture parameters, not an external texture map — open follow-up.

**If you read nothing else about Phase 4, read this.** The Phase 4 rebuild (2026-08-18)
changed what the model *does*, on the basis of measurements rather than preference:

1. **The dashboard's risk scores are now a deterministic index, not a model output.**
   They are arithmetic over real Sentinel-2 + ERA5 measurements. No ML in the path, fully
   auditable. This replaced the deck's seeded numbers.
2. **The ML model forecasts next month's soil-moisture anomaly**, not the risk level.
   Forecasting the risk level was built first and measured to have effectively no skill
   (R² of a few hundredths) — heat and rainfall anomalies have almost no month-to-month
   memory, which
   is the weather-predictability limit and not a tuning problem. Soil moisture is the one
   variable here with real memory (lag-1 autocorrelation +0.32). The evidence is
   reproducible: `ml-service/experiments/forecast_skill.py`.
3. **The previous 75.4% accuracy figure was not measuring anything real.** Its label was a
   formula over the model's own inputs, so the task was arithmetic recovery, and its
   5-fold CV shuffled temporally autocorrelated rows, which leaks. Both are fixed; don't
   compare the new numbers to the old one, they measure different things.

**Immediate next step**: none required — all artifacts are current as of 2026-09-28.
Do NOT re-enable `USE_SOILGRIDS_PROFILES` without first solving the scale mismatch (see
"Soil-normalization bug" below).

One thing gates real Phase 6 progress and it is not solvable by writing code: no observed
loss data exists, so nothing financial is validated against outcomes.

The multi-model CMIP6 ensemble is NOT blocked — `.env` is present at the repo root with all
five credentials set, `CDS_API_KEY` included. (Commit bcfcaa8's message claims `.env` is
missing; that claim is wrong. It came from checking for the file inside `ml-service/`, but
`load_dotenv` reads `ml-service/../.env`, i.e. the repo root.)

**Environment/setup facts a fresh session needs, not just code inspection**:
- Local Postgres runs via `docker compose up -d db` — the app will fail to connect without it.
- Airflow (`docker compose up -d airflow`) needs its own Postgres metadata DB
  (`airflow-db` service) — do NOT let it fall back to SQLite, see Phase 3's Airflow
  debugging log for why that broke.
- `.env` (gitignored, not in the repo) holds 4 real credentials already registered and
  verified working: `NASA_EARTHDATA_TOKEN` (expires 2026-10-16 — regenerate at
  urs.earthdata.nasa.gov if it's past that), `CDS_API_KEY`, `COPERNICUS_CLIENT_ID`,
  `COPERNICUS_CLIENT_SECRET`. If `.env` is missing/empty, ask Sahil for these again
  rather than re-deriving credential-acquisition steps from scratch — that whole journey
  is already documented in Phase 3 below.
- ml-service's Python deps live in `ml-service/.venv/` (gitignored) — run
  `pip install -r ml-service/requirements.txt` there if it's missing. Phase 4 added
  `torch` and `shap`; both work on this venv's Python 3.14 (torch 2.13, shap 0.52).
- **Runbook**, in dependency order, from `ml-service/`:
  - Phase 4: `python build_history.py` (~10 min, refetches all 18 regions) ->
    `python dataset.py` (rebuilds the panel, prints the class distribution) ->
    `python train_xgb.py` -> `python train_lstm.py` -> `python validate_events.py` ->
    `python backfill_db.py` (rewrites the app's risk scores).
  - Phase 5: `python build_projections.py` (~12 min, 36 CMIP6 requests — only needed when
    the region set, model or horizons change) -> `python scenarios.py` ->
    `python finance_report.py` -> `python simulate.py`.
  - Airflow's `climavex_weekly_retraining` runs all of this weekly EXCEPT
    `build_projections.py`, on purpose: multi-decade climate deltas cannot change week to
    week, and re-downloading them would burn CDS quota for an unchanged number.
- The ML service must be running for the region pages' drought-forecast card:
  `python -m uvicorn app.main:app --port 8001` from `ml-service/`. Everything else in the
  app degrades gracefully without it — `/model` reads artifacts straight off disk, and the
  forecast card simply doesn't render.
- One never-explained file sits in the repo root: `_...#882250.pdf` (long space-padded
  filename). Untouched all project long because Sahil never said what it is — don't
  move, delete, or read it without asking first.
- Sahil is a complete ML beginner using this project to learn ML as a field — default to
  explaining concepts and reasoning as you go (per his explicit request), not just
  executing silently, unless he says otherwise.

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
- [x] Set up Prisma + Postgres/PostGIS schema (farms, regions, portfolios, risk scores, alerts)
      — deferred to Phase 2 at the time (Phase 1 UI ran on mock data); done there, see Phase 2
- [x] Set up local Postgres via Docker for dev DB — done in Phase 2 (`docker-compose.yml`);
      Neon deferred to actual deployment, not needed for local dev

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

## Phase 3 — Data ingestion pipeline — DONE (2026-08-17)
Complete except two explicitly-deferred items (MODIS, soil data — Sahil's calls, not
blockers; see below). Everything else — real ingestion, validation, temporal alignment,
and genuinely automated weekly scheduling via Airflow — is built and proven live, not
just coded.
- [x] **Sentinel-2 vegetation-index ingestion.** `ingest/sentinel2.py` calls the real
      Copernicus Statistical API (NDVI evalscript) for all 6 regions. **Verified live**:
      `/regions/karaman-mustafa-demir-wheat` shows real NDVI 0.14 (post-harvest wheat
      stubble — correct for August).
  - Debugged: `resx`/`resy` were sent in meters against a CRS84 (degree) bbox — fixed to
    degree-scale (~11m/pixel).
- [x] **ERA5 reanalysis ingestion (MGM substitute).** `ingest/era5.py` +
      `ingest/parse_era5.py` + `ingest/run_era5_ingestion.py`. **Verified live for all 6
      regions**: real temperature/rainfall/soil-moisture written to Postgres. Result is
      physically coherent — zero rainfall everywhere (peak Turkish summer drought),
      Şanlıurfa hottest at 33.9°C (GAP region, correct), soil moisture critically low.
      `/regions/sanliurfa-cotton-zone` confirmed showing these real values live.
  - Debugged two real bugs: (1) CDS requires manually accepting each dataset's license on
    their website first (403 "required licences not accepted") — not fixable via API,
    Sahil clicked Accept on both ERA5's and CMIP6's license pages. (2) Region bboxes
    (~0.02°, tuned for Sentinel-2's fine resolution) were smaller than ERA5's native 0.25°
    grid, cropping to zero data points — padded to a 0.3° minimum. (3) Windows' default
    console codepage (cp1252) crashed on Turkish region names ("İzmir", "Şanlıurfa") —
    forced UTF-8 stdout.
  - Soil moisture unit conversion documented in `parse_era5.py`: ERA5 gives volumetric
    water content (m³/m³), normalized to our 0-100 scale against generic wilting-point/
    field-capacity constants (0.10/0.40) since we don't have soil-type-specific data —
    an approximation, not exact; may explain the uniformly-low readings across regions.
- [x] **CMIP6 raw data retrieval — proven working**, `ingest/cmip6.py` +
      `ingest/parse_cmip6.py`. Pulls both SSP2-4.5 and SSP5-8.5 per Sahil's decision.
      Verified: real 2030 monthly temperature + precipitation for Karaman, showing a
      physically correct seasonal cycle (cold dry winters ~3-7°C, hot dry summers up to
      31°C, rain concentrated Nov-Dec, near-zero Jul-Sep).
  - Debugged: requesting `near_surface_air_temperature` + `precipitation` together in one
    `variable` list silently dropped one of them (no error) — fixed by requesting each
    variable in its own API call. Also needed the same grid-padding fix as ERA5, but
    coarser (~2° minimum, matching the MPI-ESM1-2-LR model's native resolution).
  - **Deliberately NOT wired into `scenario_points` yet.** Turning "12 months of raw
    temp+precip" into the deck's 0-100 baseline/dry-season-stress/flood-shock/mitigation
    risk-score chart is a modeling decision (how do the variables combine into a score?
    what does "mitigation" even mean against a raw climate projection, which has no
    policy-intervention concept?) — that's Phase 5 (financial/Monte Carlo integration)
    territory with real design thought needed, not an ingestion detail. See
    `parse_cmip6.py`'s docstring for the same reasoning.
- [x] **Cleaning / validation layer.** `ingest/validate.py` — plausible-range clamping
      (physical limits, e.g. NDVI∈[-1,1], temp∈[-30,55]°C) applied to every value before
      it reaches Postgres, logging whenever a value actually gets clamped. Also fixed
      **temporal alignment**: Sentinel-2 and ERA5 used to write two separate partial
      snapshot rows per region per cycle; `ingest/run_full_ingestion.py` now fetches both,
      merges them into one dict, and writes ONE combined row per region per cycle —
      verified in Postgres (single row, both real NDVI and real weather fields together,
      same timestamp).
- [x] **Airflow DAG for scheduled ingestion — built, deployed, and PROVEN END-TO-END via a
      real triggered run** (2026-08-17), not just a manually-run script:
      `airflow/dags/climavex_ingestion_dag.py` (dag_id `climavex_weekly_ingestion`,
      `schedule="@weekly"`, matches the deck's stated
      cadence), running `ingest.run_full_ingestion` inside a Docker container built from
      `airflow/Dockerfile`. **Verified: triggered via `airflow dags trigger`, ran for real
      against live Sentinel-2 + ERA5 APIs, state=success, and fresh combined snapshot rows
      for all 6 regions landed in Postgres with zero manual intervention beyond the
      trigger itself** (`recordedAt` timestamps confirmed matching the run).
  - This took real debugging — five distinct failures, each a genuine bug, in sequence:
    1. **GitHub rate-limited** `raw.githubusercontent.com` (429) when the Dockerfile tried
       to fetch Airflow's published dependency-constraints file at build time — confirmed
       via a direct `curl` from the host too, not Docker-specific. Dropped the constraints
       file; added `pip check` at the end of the install step as a safety net instead.
    2. That safety net immediately caught a real conflict: `ml-service`'s unpinned
       `pandas>=2.2` pulled pandas 3.0.5, which broke `apache-airflow-providers-snowflake`
       and `-google` — both bundled in the *default* `apache/airflow` image and both
       pinned to `pandas<2.2`, even though this project uses neither provider. Root fix
       (not just a version pin): switched the base image to the **`-slim`** variant, which
       doesn't bundle unrelated community providers at all.
    3. Wrong image tag format on the first slim attempt (`2.10.4-python3.12-slim` — doesn't
       exist; Airflow's actual convention is `slim-2.10.4-python3.12`, prefix first).
    4. **Looked like a hang, wasn't quite what it seemed**: `airflow standalone`'s default
       SQLite metadata backend appeared to freeze for 2+ minutes with zero new log output
       mid RBAC-permission-seed. `docker top` revealed the real state: webserver/scheduler/
       triggerer processes were all actually healthy and gunicorn workers were `[ready]` —
       `docker logs` was just showing a stale buffered stream, not reality. Root cause was
       real regardless: SQLite can't handle `standalone` mode's several concurrent
       processes writing to one file well (confirmed independently — it happened again,
       identically, on a second fresh attempt). Fixed properly with a **dedicated Postgres
       container for Airflow's own metadata** (`airflow-db` service, separate from the
       app's `db`), not just "wait longer."
    5. First real triggered run failed in 11 seconds (too fast to be a live-API issue) with
       `PermissionError: [Errno 13] Permission denied: '/opt/ml-service/artifacts'`. Root
       cause: Docker's `COPY` instruction always writes as **root** during the build
       regardless of the active `USER` directive (that only governs `RUN`/`CMD`) — the
       *first* `COPY` in the Dockerfile (`requirements.txt`, no `--chown`) silently left
       the parent `/opt/ml-service` directory root-owned, which blocked the non-root
       `airflow` user from creating *any* new subdirectory under it later — including one
       explicitly `--chown`'d in a later `COPY`. Fixed by adding `--chown=airflow:root` to
       **every** `COPY` in the file, not just the last one.
  - Second triggered run (after all 5 fixes): succeeded end-to-end in ~5 minutes, matching
    the manual-script runtime — Airflow adds zero overhead once actually working correctly.
- [x] **NASA MODIS vegetation ingestion — DONE, built via the token-only route** (2026-08-17,
      after Sahil asked to revisit it). AppEEARS (the convenient point-extraction tool)
      still needs actual Earthdata username/password — declined to ask for that — so this
      goes around it entirely: `ingest/modis.py` queries NASA's public CMR catalog for the
      MOD13A3 (1km monthly NDVI) granule covering each region, downloads it directly from
      LP DAAC Cloud with the bearer token (confirmed: unlike AppEEARS, direct LP DAAC
      downloads accept it fine), and `ingest/parse_modis.py` parses the legacy HDF4-EOS
      format with `pyhdf` — which, contrary to its Windows-install reputation, just worked.
  - Real sinusoidal-grid math (MODIS's own tiling projection, not the lat/lon a
    region is stored in) verified against an actual downloaded granule: all 6 regions
    fall into just 2 tiles (h20v05, h21v05) covering the whole of Turkey, so only 2
    granule downloads needed total, not 6.
  - Debugged one real gotcha: MODIS's `scale_factor` attribute is a **divisor**
    (raw ÷ scale_factor = NDVI), not a multiplier like NetCDF's usual CF convention —
    using it as a multiplier first gave nonsense values (~20 million instead of ~0.2).
  - **Cross-validated against Sentinel-2's real readings for the same regions/period**
    (not just "a number came out"): Antalya 0.1993 (MODIS) vs 0.1977 (Sentinel-2),
    Şanlıurfa 0.1694 vs 0.1696 — near-identical. Central Anatolia diverges more (0.40 vs
    0.20), explainable: it's a 670,000ha region where MODIS's 1km centroid pixel and
    Sentinel-2's small sample bbox can land on different land cover.
  - Not yet wired into Postgres/the dashboard — built and proven as a standalone,
    verified pipeline (same scope boundary as CMIP6's raw-data proof). Wiring it in as a
    genuine second vegetation-index source (vs. just replacing Sentinel-2's number) needs
    a small schema addition — ask Sahil before doing that migration.
- [x] Soil & land-use data ingestion — deferred here on 2026-08-17 (SoilGrids unreachable
      at the time), **done 2026-08-19**: `ingest/soil_properties.py`, real per-region
      wilting-point/field-capacity for 13/18 regions, replacing `parse_era5.py`'s generic
      constants. See Phase 4's "Soil moisture" section for the full story, including why
      the other 5 regions still fall back and what it changed downstream.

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

## Phase 4 — AI risk modeling — DONE (2026-08-18)

Rebuilt from the data layer up. The earlier Phase 4 work (synthetic proof-of-concept, then
a 114-sample "real" run reporting 75.4% ± 7.1% CV accuracy) is superseded and its files are
deleted — `train.py`, `train_real.py`, `build_real_dataset.py`. Read the "START HERE"
summary above before the detail below.

### What was wrong with the previous Phase 4, found by inspecting its outputs
- **Two of five risk classes were arithmetically unreachable, not under-sampled.** The old
  label needed soil moisture near 0 *and* heavy rainfall in the same month to reach level 5
  — physically contradictory, since rain wets the soil layer ERA5 measures. PLAN.md had
  recorded this as a data-collection gap that more regions would fill. That diagnosis was
  wrong: no amount of real data produces an observation the label forbids.
- **Soil moisture was double-counted.** `drought_index` *was* `100 - soil`, and the formula
  added `0.20*(100-soil)` on top, so one variable carried 58% of the label (37 of ~52
  average points). Rainfall carried 2.5, because 60% of rainfall readings were exactly
  `0.00` — an artifact of sampling one day per month.
- **The label was a function of the model's own inputs**, so training was formula recovery.
  The 100%-accuracy first run was the symptom; adding N(0,6) noise lowered the number
  without making the task meaningful.
- **The 5-fold CV shuffled temporally autocorrelated rows**, putting near-duplicates of the
  validation rows into training.

### Data (`build_history.py`, `dataset.py`)
- [x] **18 regions x 103 months (2018-01 to 2026-07), 1822 region-months** — up from 6
      regions x 19 months. The 6 product regions plus 12 training-only ones (Rize, Ordu,
      Samsun, Adana, Erzurum, Van, Aydın, Çanakkale, Nevşehir, Diyarbakır, Manisa,
      Tekirdağ), chosen to span Turkey's real agro-climatic range: **377 mm/yr in Karaman to
      1923 mm/yr in Rize**, 6.3 °C in Erzurum to 19.9 °C in Adana. Training-only regions
      never enter the app, the DB, or the weekly ingestion DAG.
- [x] **Switched ERA5 to the monthly-means product.** The old path sampled the 15th of each
      month from the hourly product, so "monthly rainfall" meant "rain that fell on the
      15th" — zero for 60% of months. Monthly means are exact by construction, a far smaller
      download, and return in ~80s. Zero-rainfall rows fell from 60% to 0.3% (6 of 1854).
- [x] **`build_history.py` makes the backfill reproducible.** The previous history was built
      by hand at a REPL and could not be regenerated from the repo — a real problem for data
      that feeds a model: if you cannot rebuild the inputs, you cannot audit the outputs.
- [x] Real bug found and fixed: a `P1M` Sentinel-2 bucket starting on the 1st runs to the
      1st of the *next* month, so a range ending on the 31st silently returns **zero buckets
      with HTTP 200 and status "OK"**. Every region was quietly losing its final month.

### Risk index — what the dashboard actually shows (`dataset.py`)
- [x] **Anomalies, not absolutes.** Every region-month is scored against that region's own
      climatology for that calendar month — 40 mm of July rain is a drought signal in Rize
      and a wet month in Konya. Same construction as operational drought indices (SPI,
      Kogan's VCI/TCI); gaussian standardized anomalies rather than SPI's gamma fit, since
      8-9 samples per region-month is too few to fit a shape parameter.
- [x] **Hazards combine by dominance, not averaging**:
      `worst + (100-worst)*(0.25*second/100)`. Preserving the maximum is the difference
      between "rare" and "unreachable" — the obvious `0.8*worst + 0.2*second` caps a single
      catastrophic hazard at 80 and left level 5 with **a single example in the whole panel**.
- [x] **Structural + anomaly split**, so a normal month in a semi-arid basin does not score
      zero risk: `risk_score = 0.40*structural + 0.60*anomaly`.
- [x] **All five classes now populated**: 3.5% / 18.5% / 62.2% / 14.3% / 1.6%.
- [x] **Climatology leakage fixed**: anomalies are measured against months before
      `CLIMATOLOGY_REFERENCE_END = 2024-08-01`, so no validation or test month helps define
      the baseline it is later judged against. This was invisible in the accuracy numbers
      and cost most of the apparent skill once corrected — the vegetation model's anomaly
      correlation fell from +0.387 to +0.030 when the leak was closed.

### Models (`train_xgb.py`, `train_lstm.py`, `experiments/forecast_skill.py`)
- [x] **The target was chosen by measurement, not preference.** Three candidate tasks were
      built and scored on identical leak-free temporal holdouts:

      | Task | Result |
      |---|---|
      | Forecast next month's risk level | **No usable skill** — R2 of a few hundredths; regression MAE is level with simply predicting the training mean |
      | Nowcast NDVI from concurrent weather | **No skill** over climatology (R2 -0.05); monthly NDVI anomalies are mostly measurement noise (autocorrelation +0.16) |
      | Forecast next month's soil-moisture anomaly | **Real skill** — soil moisture has genuine physical memory (autocorrelation +0.32) |

      `experiments/forecast_skill.py` reproduces all of it. Keep that file: without it, the
      obvious question "why not just predict the risk score the product displays?" has no
      answer in the repo, and someone will rebuild a model that cannot work.
- [x] **Deployed model: 1-month soil-moisture anomaly forecast** (agricultural drought early
      warning). Held-out test (2025-08 to 2026-07, scored once):
      **R2 +0.387 vs persistence, +0.113 vs climatology, correlation +0.334.**
      Both baselines are reported because beating climatology alone would prove nothing more
      than that soil moisture is autocorrelated. **Skill is gone by a 2-month horizon**
      (R2 -0.01 vs climatology) — stated, not hidden.
- [x] **LSTM built to answer a question, not to tick a box**: does month order carry signal a
      flattened tree model cannot use? Identical features, splits and baselines.
      **R2 +0.410 against XGBoost's +0.387 — a +0.023 difference, i.e. no meaningful
      advantage.** All 32 configurations in the hyperparameter sweep landed within a 4% band,
      which says the ceiling is data-limited, not architecture-limited. The deployed forecast
      therefore uses XGBoost: seconds to train, and exact TreeSHAP.
- [x] **Temporal splits throughout** (train <=2024-07, validation 2024-08 to 2025-07, test
      2025-08 to 2026-07), plus expanding-window CV. Never shuffled — adjacent samples share
      overlapping input windows. LSTM input scaling uses training-split statistics only.
- [x] **SHAP**: exact TreeSHAP, surfaced on `/model` and per region. The top driver is **last
      month's rainfall anomaly**, which is what the physics predicts — an attribution ranking
      that disagreed with the physics would be a reason to distrust the model.

### Validation against real events (`validate_events.py`)
- [x] Backtested the index against six documented Turkish climate events (2020-21 Central
      Anatolian drought, summer 2021 Mediterranean heat, August 2021 Black Sea floods,
      March 2023 Şanlıurfa floods, August 2023 heat wave, 2024 record heat).
      **18 of 37 event region-months flagged (49%) against a 15% chance level — 3.3x.**
      Both flood events scored 100%.
- [x] Misses are informative rather than hidden: a 5-month drought flags its peak months, not
      all five, and Konya's August 2024 "miss" was verified as correct data (24.3 °C against
      a 24.7 °C normal — 2024's extreme month there was June, which the index caught at the
      99th percentile).
- [x] Caveats stated in the output: 18 sampled points are not national coverage, and ERA5
      monthly means cannot represent a sub-monthly flash flood.

### Wired into the live app
- [x] **`backfill_db.py`** replaced the 6 seeded deck risk scores with **615 monthly risk
      scores** computed from real data, plus the matching historical climate snapshots.
- [x] **`ingest/score_snapshot.py`** — every weekly ingestion now scores the snapshot it just
      wrote, in the same run. Previously ingestion wrote measurements that nothing scored, so
      the dashboard showed fresh readings beside a stale number.
- [x] **Training/serving skew found and fixed.** Live ingestion sampled a *partial* month from
      the hourly product and scored it against *full-month* climatology. The first half of
      August is reliably hotter than the August mean around the Mediterranean, so this read as
      a +3 sigma heat anomaly and put **three of six regions at level 5 at once** (Antalya
      99.3). Both halves were correct alone and only wrong together. Live ingestion now uses
      the same monthly-means product, calendar-month boundaries and NDVI aggregation as the
      historical path, for the last *complete* month. Scores returned to a plausible
      36.9-59.2. The cost — "live" means last complete month — is the honest resolution for a
      monthly index, and ERA5's ~5-day publication latency ruled out true real-time anyway.
- [x] FastAPI service (`/health`, `/index/{id}`, `/score`, `/forecast/{id}`) keeps the
      deterministic index and the prediction **explicitly separate**, because a lender reading
      a risk score should know which one it is. Next.js proxies it via
      `/api/regions/[id]/forecast` rather than exposing the internal service to browsers.
- [x] `/model` page rebuilt: both baselines, the LSTM-vs-XGBoost comparison, SHAP attribution,
      attribution by lag, and the event backtest. Region pages carry a drought-forecast card
      with per-prediction SHAP contributions translated into plain language.
- [x] **`airflow/dags/climavex_retraining_dag.py`** — weekly (Sundays 03:00): refresh history
      -> train XGBoost -> train LSTM -> backfill scores, with event validation in parallel.
      The climatology reference period is deliberately **not** advanced automatically: moving
      it silently redefines "normal" and every historical score with it, which is a human
      judgement call rather than a scheduler's.

### Known limits, stated plainly
- **Labels are still engineered.** The index is a formula over real measurements, not an
  observed outcome. Real supervision would be yield losses, insurance claims, or loan
  defaults per region-month, which this project does not have. Every accuracy number means
  "recovers a climate-stress index", never "predicts farm losses". This is the biggest single
  gap between this and a system anyone could underwrite with.
- **Forecast skill is modest and single-horizon** — useful as early warning, not precise
  enough to price against on its own.
- ~~NDVI anomalies are noise-dominated~~ **Partially fixed 2026-08-18** — see below.
- ~~Soil moisture normalized against generic constants~~ **Infrastructure built 2026-08-18,
  currently running on the fallback** — see below.

### NDVI cloud/water masking (2026-08-18) — real fix, measured
The evalscript's only defence against contamination was `maxCloudCoverage: 40`, a
SCENE-level filter that says nothing about whether the specific pixels inside a small
(~1-10 sq km) region box are themselves cloud, shadow, or something that isn't cropland
at all. Added per-pixel masking via Sentinel-2 L2A's Scene Classification Layer (SCL),
a band every L2A product already carries — no new data source needed.

A live probe (İzmir, Jan 2023) found something more specific than "cloud contamination":
SCL values in that box ranged 2-6, meaning WATER pixels (a reservoir edge or irrigation
channel) were being averaged into what's meant to be a vegetation index — raw NDVI
touched -0.99, water's spectral signature, which no cloud filter could ever catch.
Masked to the standard agricultural-monitoring set (vegetation + bare soil + unclassified
only). Measured effect on that probe: noDataCount went from 0 to ~4.5-5.1% of pixels
excluded, and the extreme negative NDVI values shrank from -0.99 to -0.28..-0.51.

Full history rebuilt on the new evalscript (`build_history.py`, 2026-08-18): 1789
region-months of NDVI (was 1822 under the old evalscript — the drop is real pixels now
correctly excluded, not a bug). Downstream: XGBoost R² vs persistence +0.390 (was ~+0.39),
LSTM +0.416, event backtest 16/37 (43%, was 18/37 49%) still significant at p=0.0001
against both nulls — no meaningful regression, and the underlying signal is now measurably
cleaner. `ingest/sentinel2.py` has the full mechanism and citation.

### Soil moisture: per-region normalization — REVERTED 2026-09-28 (bug)

**Superseded — read "Soil-normalization bug" in START HERE first.** The write-up below
is kept as the record of what was tried; its "real improvement" and "expected, not a
regression" conclusions were wrong.
`ingest/soil_properties.py` (2026-08-18/19) replaces the flat `WILTING_POINT_M3M3=0.10` /
`FIELD_CAPACITY_M3M3=0.40` used for every region regardless of soil type with real,
per-region values: SoilGrids v2.0 (ISRIC, public REST API, no auth) texture (sand/clay/
organic carbon, depth-weighted to ERA5 swvl1's 0-7cm layer) run through Saxton & Rawls
(2006), a standard published pedotransfer function. **This matters more than a rounding
fix**: `add_structural_exposure` (dataset.py) percentile-RANKS raw `soil_moisture_pct`
across all 18 regions, and a sandy soil and a clay soil reading the same raw ERA5 value
hold very different amounts of water actually available to a plant's roots.
`structural_exposure` carries 40% of the risk-score weight, so ranking every region on
one flat scale was a real error, not noise.

**First attempt (2026-08-18) landed on a genuine ISRIC outage**: `503 Service Temporarily
Unavailable` for all 18 regions, confirmed sustained across a full retried run. Fell back
safely everywhere, reproducing the old behaviour exactly (confirmed by diff — the ERA5
history file was byte-identical). Zero regression, zero improvement that session.

**Second attempt (2026-08-19) found the outage had left a scar.** Re-running after the
outage cleared still returned "incomplete" for every region — diagnosed live rather than
assumed: the API was answering `200` again, but the EXACT coordinates hit during the
previous day's `503` storm were still returning every value as `null`, while a point moved
as little as 1km away returned real data immediately and on repeat. A poisoned cache entry
keyed to the precise coordinate, not a real data gap — confirmed on 16 of 18 stored region
coordinates. Fixed with a bounded nearby-offset retry (cardinal directions, then
diagonals, up to ~2km) in `fetch_texture`, which is a defensible move at SoilGrids'
250m resolution — soil texture doesn't meaningfully change over that distance.

**Result: 13 of 18 regions now have real per-region wilting point / field capacity.**
Antalya, İzmir, Konya, Rize and Adana — all coastal or dense urban coordinates — stayed
null out to ~5.5km in every direction tested, which reads as genuinely sparse coverage
there rather than the cache artifact, and correctly fall back to the flat constant
(loudly: `"source": "fallback-flat-constant"` per region in `artifacts/soil_profiles.json`).

**Downstream effect, measured, not assumed — full runbook re-run:**
- XGBoost R² vs persistence **+0.437** (was +0.390 pre-fix) — real improvement.
- LSTM +0.438; the XGBoost/LSTM gap nearly closed (+0.001, was +0.026) — sequence
  structure now adds almost nothing on top of the flattened features, worth a look
  later but not chased down under this session's time constraint.
- Event backtest **18/37 (49%)**, up from 16/37 (43%) pre-fix, still p=0.0001 against
  both nulls.
- `SOIL_RESPONSE` refit: `{0.478, -0.073}`, R² **dropped** from 0.480 to 0.271 — expected,
  not a regression. Under the old flat constant every region's soil moisture responded to
  a given rain/temp anomaly identically BY CONSTRUCTION; with real per-region texture,
  sensitivity genuinely differs by region (a sandy soil's narrower field-capacity/wilting-
  point band produces a sharper swing per rain event than clay), so one pooled coefficient
  across all 18 regions now explains less of a genuinely more heterogeneous relationship.
  A per-region fit would recover more of it — not done here since `SOIL_RESPONSE` is used
  as a single global constant throughout `scenarios.py`.

If the remaining 5 regions' coverage gap turns out to also be a transient cache artifact
rather than real sparse coverage, re-running `python -m ingest.soil_properties` later may
recover them too — the offset search is bounded to ~2km and wasn't widened further given
time constraints, not because a wider search was ruled out.

## Phase 5 — Financial integration — DONE (2026-08-18)

Converts the climate risk index into credit, insurance and subsidy terms, and projects it
forward under CMIP6. Built autonomously; every calibration decision below was made in the
absence of loss data and is documented as such.

### The calibration position, stated first
This project has no observed defaults, claims or yield losses. Nothing financial here is
*fitted* — it is *structured* and *anchored*:
1. **Every absolute level is anchored to a published figure**, cited inline with its date.
2. **The climate index never sets the level, only the distribution.** It redistributes a
   published portfolio base rate across regions, so the portfolio average always reproduces
   the anchor and only the relative ordering comes from our model.
3. **Everything unanchored is a named `ASSUMPTION_` constant with a sensitivity analysis.**

Anchors used (`ml-service/finance.py`):
| Value | Figure | Source |
|---|---|---|
| Agricultural NPL | 2.4% (June 2016) | TCMB research blog — the only agriculture-specific Turkish figure found; a decade old, treated as order-of-magnitude |
| All-sector NPL | 2.29% (March 2026) | BDDK monthly bulletin — carried only as a cross-check |
| State premium subsidy | 50–70%, 70% for village-based yield insurance (the product covering drought) | TARSİM |

### CMIP6 scenarios (`build_projections.py`, `scenarios.py`)
- [x] **36 CMIP6 requests** — 6 regions x {historical 2005-2014, SSP2-4.5, SSP5-8.5} x
      {temperature, precipitation}, MPI-ESM1-2-LR, horizons 2030 (2026-2035) and 2050 (2046-2055).
      Ten-year windows because a single projected year is weather, not climate.
- [x] **Delta-change bias correction, not raw model output.** Measured, not assumed: CMIP6 puts
      Karaman's July at 28.9 °C against an observed ~24-25 °C, a **+4 °C warm bias** from a ~1.9°
      grid cell smearing a basin together with its surroundings. Raw absolutes fed into an
      ERA5-calibrated index would report a permanent heatwave in every scenario including the
      baseline. Additive delta for temperature, multiplicative ratio for precipitation (an
      additive rainfall delta can drive a dry month negative; a ratio cannot).
- [x] **Projection re-scores the ACTUAL observed months** under the shifted climate, so real
      variability, persistence and cross-region correlation are preserved exactly and only the
      baseline moves. Anomalies are re-measured against the **unshifted** climatology on
      purpose: risk is relative to what farms and irrigation are currently adapted to, so a
      hotter future must read as elevated risk rather than normalize away.
- [x] **Soil moisture is projected** through a first-order empirical response fitted on the
      panel (`z_soil ~ 0.623*z_rain − 0.124*z_temp`, R² 0.50, signs physically correct). CMIP6
      supplies no soil variable and holding soil fixed would neuter the exercise. Vegetation is
      **not** projected — CMIP6 has no NDVI, and Phase 4 measured that weather does not predict
      NDVI anomalies here anyway.
- [x] Real bug fixed: the CMIP6 parsers returned `month` but not `year`, which is harmless for a
      single-year request and silently wrong for a multi-decade one — there is no way to separate
      a 2030 window from a 2050 one without it.

### Credit, insurance and subsidy (`finance.py`, `portfolio.py`, `finance_report.py`)
- [x] **PD mapping**: `logit(PD_i) = α + β·z_i`, with α solved by bisection so the
      exposure-weighted mean reproduces the 2.4% anchor exactly. Log-odds form keeps every PD
      inside (0,1); a linear map would return negative probabilities for low-risk regions.
      Result: **1.83%–3.26% across regions, 2.40% weighted**, expected credit loss TRY 1.59m on
      TRY 147.3m exposure.
- [x] **Sensitivity on β**, the one parameter that cannot be estimated without real defaults,
      including **β = 0 as an explicit null model**. Total expected loss is identical in every
      row — β redistributes risk, it never invents portfolio-level risk.
- [x] **Insurance premium**: frequency x severity, with frequency **measured** as the fraction of
      region-years containing a level-5 month, then **credibility-weighted** (Bühlmann,
      `Z = n/(n+K)`, K = 9 years) toward the 18-region portfolio rate. Portfolio commercial
      premium **7.94% of sum insured**.
- [x] **Subsidy**: TARSİM's flat 70% scheme, reported beside a risk-targeted allocation of the
      same budget so the trade-off is explicit — flat is fair per lira insured, targeted is fair
      per unit of hazard. Neither is recommended; that is a policy choice.

### Monte Carlo (`simulate.py`)
- [x] **Gaussian copula, 50,000 simulated years per scenario.** Marginals are each region's
      empirical annual-risk distribution; dependence is the measured Spearman correlation of
      annual risk between regions (**mean 0.54**), shrunk 20% toward the identity because 9
      annual observations of a 6x6 matrix is mostly noise. Defaults are drawn loan by loan, so
      idiosyncratic risk still diversifies and only the climate driver is shared.
- [x] **The headline result — correlation is not diversifiable.** Treating regions as
      independent puts baseline VaR99 at TRY 3.28m instead of TRY 3.60m, understating the tail
      by **10%**. That gap is the entire reason this is simulated rather than computed in closed
      form: droughts settle over basins, not districts.
- [x] Portfolio loss under scenarios (VaR99, vs baseline TRY 3.60m):
      SSP2-4.5 2030 **+55%**, SSP2-4.5 2050 **+64%**, SSP5-8.5 2030 **+34%**, SSP5-8.5 2050 **+113%**.

### Three real bugs, each found by cross-checking outputs rather than reading code
1. **Premium rate of 25% of sum insured** — roughly five times any real crop insurance rate. Two
   compounding errors: counting level-4 ("High") *months* as damaging events, and annualizing
   them with `1-(1-p)^12`, whose independence assumption is plainly false since drought months
   arrive consecutively. Fixed by counting loss **years** directly at level 5.
2. **Zero and 20%+ premiums** for individual regions — Central Anatolia recorded no level-5
   months in 9 years and was priced at zero. One region-year is worth 11 points of frequency at
   this sample size, so both figures were mostly sampling noise. Fixed with credibility weighting.
3. **Simulated mean loss 12.7x the analytic expected loss**, with every component correct in
   isolation. Two causes: the PD mapping was calibrated on cross-region spread (σ ≈ 1.1 points)
   then fed year-level scores spanning 60–98, turning a normal bad year into a 13-sigma event;
   and the logistic is convex here, so the average of PDs exceeds the PD of the average score
   (Jensen). Fixed by calibrating over the full score **distribution**. The cheap cross-check
   that caught it — simulated mean vs analytic EL — is worth keeping.

Also corrected: **annual peak risk saturates** (every region reaches ~80 in some summer month,
spanning just 3.4 points portfolio-wide) and collapsed PDs into a 1.92–2.25% band. The credit
driver is now the annual **mean** (6.0 points spread). Peak remains the right trigger for
insurance, where a single catastrophic month pays out — different products, different triggers.

### Wired into the app
- [x] New **`/financial`** page: per-region PD, expected loss, premium and subsidy split;
      Monte Carlo VaR99 by scenario; the correlation comparison; the β sensitivity table; and
      every anchor and assumption listed with its source.
- [x] **`ClimateScenarioChart`** replaces the seeded 4-curve chart on the region and portfolio
      pages with 5 real series (baseline + 2 pathways x 2 horizons). `/api/scenario` now serves
      the projections instead of the seeded `scenario_points` table.
- [x] Retraining DAG extended: `project_scenarios → finance_report, monte_carlo`.
      `build_projections.py` is deliberately **excluded** — CMIP6 deltas describe multi-decade
      change and cannot move week to week, so re-downloading 36 requests every Sunday would burn
      CDS quota to recompute an unchanged number.

### Known limits
- **Nothing here is validated against a financial outcome.** The structure is production-shaped;
  the calibration is not, and cannot be until someone supplies real loss history. This is the
  gate on Phase 6.
- **Single climate model, single run.** Emissions pathways barely diverge before ~2040, so the
  2030 ordering between SSP2-4.5 and SSP5-8.5 is dominated by internal variability rather than
  emissions — SSP2-4.5 shows the *larger* 2030 loss here. Only the 2050 gap reflects the
  scenarios themselves. Separating them at 2030 needs a multi-model ensemble.
- **Delta-change shifts the mean only**, so increases in climate variability — and the extra tail
  risk they bring — are not represented. Tail numbers will therefore understate.
- **VaR99 is an order of magnitude, not a capital requirement**: the correlation behind it comes
  from 9 annual observations.

## Phase 6 — Test & validate — PARTIALLY DONE (2026-08-18)

**Scope note.** Phase 6 as originally written mixes two different jobs. "Backtest
against historical disaster/loss data" is ML engineering. "User testing with sample
bank/insurer workflows" is product work and is not the AI engineer's to do. Only the
first is treated as in scope here. The same applies to Phase 7: containerising
`ml-service` and the Airflow DAG is MLOps and reasonably lands here, but the
deployment-target decision and the pilot scope are not engineering tasks.

- [x] Skill test on the event backtest (`validate_events.py`)
- [x] Change in climate variability: measured, found unmeasurable, bounded instead
- [x] Real bug found and fixed in the Phase 5 scenario path (see below)
- [ ] Backtest against **loss** data — BLOCKED, no loss history exists (see Phase 5)
- [x] **Multi-model CMIP6 ensemble** — built, 4 models, and it fixed what it was meant to
- [ ] User testing with sample bank/insurer workflows — not an AI-engineering task

### The scenario bug: a zero-delta projection was not a no-op
Found by cross-checking a sensitivity sweep against the Phase 5 headline, not by
reading code. `project_panel` dropped and rebuilt `structural_exposure` on the
grounds that "the climatology has moved" — but it never touches the `climatology_*`
columns that `add_structural_exposure` reads, so the rebuild could not reflect any
shift. What it did instead was re-rank: `add_structural_exposure` percentile-ranks
across whatever panel it is handed, callers pass the 6 product regions, so scenarios
were ranked among 6 while the baseline carried the 18-region ranking `build_panel`
produced. **Baseline and scenarios were being compared on two different scales.**

Measured: a zero-delta projection, which must by definition change nothing, moved
mean risk 50.58 → 48.63 and mean structural exposure 55.21 → 50.34. Fixing it
changed **332 of 420** values in `scenario-projections.json` (mean 2.29 risk points,
max 5.00) and left the baseline untouched — the signature of exactly this bug. Some
of Phase 5's reported +55%/+64%/+34%/+113% VaR99 increases was this artefact.

### Change in climate variability — measured, then bounded (`experiments/`)
Phase 5 shipped "delta-change shifts the mean only, so tails understate" as an
unquantified caveat. Both halves are now resolved:

- **It cannot be measured from this data** (`variance_change.py`). Ten years per
  window puts the sampling sd of `log(σ_future/σ_hist)` at 1/3, so a ratio of 1.40
  is an ordinary draw when the truth is 1.0. Against that floor, **1 of 24**
  temperature cases and **0 of 24** precipitation cases reached two standard errors
  from "no change", and the month-to-month spread of the ratios (0.339, 0.341) sat
  **on** the 0.333 noise floor — the per-month pattern is noise with no structure
  under it. Fitting a ratio to that would inject noise and label it climate, so
  `ASSUMPTION_VARIANCE_INFLATION` stays at 1.0 and is explicitly not fitted.
- **Its consequence is bounded** (`variance_sensitivity.py`). VaR99 moves **+5.2%
  per 10%** of assumed extra variability (elasticity +0.52). The baseline is most
  sensitive (+27% at ×1.3); SSP5-8.5 2050 least (+3.9%), being already saturated.
- Also found: at a ~1.9° grid, **Konya and Karaman return byte-identical CMIP6
  series**. Only **5 distinct climate signals** back the 6 regions, so any scenario
  difference the chart shows between those two comes from their observed record,
  never from the projection.

### Event backtest now carries a significance statement (`validate_events.py`)
It previously reported a raw hit rate against an asserted 15% chance level. A
uniform null is too weak: every heat event here falls in June–August, so a purely
seasonal index would beat it without any event skill. Two permutation nulls
(10,000 each) now run — unconditional, and **season-matched** (same calendar month,
other years), which is the one that matters.

**Result: 18/37 region-months flagged (49%) against a 15% unconditional and 16%
season-matched null, p = 0.0001 on both.** The index does distinguish real event
months from ordinary months of the same season. The two nulls nearly coincide
because the hazard columns are anomaly-based and so carry little raw seasonality.

### Multi-model CMIP6 ensemble (`build_projections.py`, `ingest/cmip6.py`)
Phase 5's single model was the binding limitation on the whole scenario story. Now
**4 models across 4 centres spanning ECS 2.6–5.3 K**: MPI-ESM1-2-LR (3.0), MIROC6
(2.6), IPSL-CM6A-LR (4.6), UKESM1-0-LL (5.3). Models are chosen to span climate
sensitivity *and* independent lineage — models sharing a code ancestor share their
errors, so an ensemble of close relatives double-counts one point of view. Each model
is delta-corrected against **its own** baseline before averaging; pooling raw absolutes
across different grids and biases would be meaningless.

**It fixed the defect it was built for.** At 2030 SSP5-8.5 now exceeds SSP2-4.5 in all
six regions — the physically correct ordering, which the single model got backwards.
But the 2030 gap (~0.05 °C) is an order of magnitude below the across-model spread
(~0.6 °C), so the ensemble also *demonstrates* the two pathways are not separable at
2030 rather than asserting it. At 2050 the gap (Konya +1.64 vs +2.27 °C) is comparable
to the spread, and SSP5-8.5 is worse in every region.

**Request shape fixed too.** The old code requested one box per region, but `area` is
only a crop — six identical grid pulls for the same cells. Turkey is now downloaded
whole once per model/experiment/variable and each region read out locally: **30
requests for 5 models where the old shape needed 180**. Runtime 1261s.

**NorESM2-LM excluded, documented in `UNAVAILABLE_MODELS`.** Both SSP experiments
download fine but both historical requests fail server-side with `RoocsValueError`
behind HTTP 400, reproducible on retry, while the identical request shape succeeds for
the other four. No baseline means nothing to bias-correct against. The completeness
guard in `build_projections.py` caught it automatically. Cost worth stating: it was the
ECS 2.5 low-sensitivity anchor, so the ensemble's low end now rests on MIROC6 alone.

Output carries `deltas` (ensemble mean, so `scenarios.py` is unchanged), plus
`ensembleSpread` and `perModelDeltas` — a projection without its disagreement invites
more confidence than a climate model can support. Variance elasticity re-measured on
the ensemble: **VaR99 +4.0% per 10%** of assumed extra variability (was +5.2% on the
single model; less headroom because ensemble scenarios are more severe). Not re-run
against the later NDVI-fix rebuild (`experiments/variance_sensitivity.py` reads a frozen
finance report, so this needs an explicit re-run, not just a rebuild elsewhere, to stay
current) — the per-scenario sensitivity numbers a few paragraphs below were spot-checked
against the new panel via `simulate.py` and hold, so this portfolio-mean figure is very
unlikely to have moved meaningfully, but it is not independently confirmed the way the
other headline numbers on this page are.

### Artifacts current as of 2026-08-19 (post-ensemble, post-NDVI-fix, post-soil-fix)
Re-run three times this session: when Docker/Postgres came back up (ensemble), after the
NDVI cloud/water-masking fix rebuilt the history and panel, and after real per-region soil
normalization went live for 13/18 regions. **Re-run again 2026-09-28 after reverting the soil-normalization bug** — every artifact
below is back to the pre-bug values: premium rate **8.06%** of sum insured, PD 1.82%
(Central Anatolia) to 3.08% (Antalya), 2.40% weighted. Current VaR99:

| Scenario | VaR99 (TRY) | vs baseline |
|---|---|---|
| baseline | 3,626,331 | — |
| SSP2-4.5 2030 | 6,415,537 | +76.9% |
| SSP2-4.5 2050 | 9,485,460 | +161.6% |
| SSP5-8.5 2030 | 6,592,713 | +81.8% |
| SSP5-8.5 2050 | 12,661,124 | +249.1% |

(Three earlier, now-stale versions were reported across this session, each superseded by
a real fix landing: pre-bugfix, post-ensemble, post-NDVI-fix. The story hasn't moved
across any of them: correlation matters, 2030 is not separable between pathways, 2050
clearly is, and the tail keeps getting worse as more real signal replaces placeholder
constants — which is itself worth noting rather than being reassured by the number
settling down, since it hasn't yet.)

**Resolved: why `ssp5_8_5|2050` VaR99 is flat under variance inflation, while
baseline rises a clean +29.9% at x1.30 (re-confirmed on the post-NDVI-fix rebuild:
ssp5_8_5|2050 now −1.3% at x1.30, same-signed and same-sized as before — the mechanism
holds, it is not an artefact of the earlier panel).** Not simple 100-ceiling saturation — only
~1% of region-months sit at exactly 100, unchanged across every inflation factor. The
real mechanism is an asymmetry in `_one_sided()` (`dataset.py`), the sigmoid that turns
a z-score into a 0–100 hazard, interacting with an already-shifted climate:

- Variance inflation stretches each month's temperature around its OWN historical
  (pre-shift) mean, and the scenario's fixed warming delta is added afterward.
- **Historically-hot months** (positive pre-shift anomaly) sit near the sigmoid's
  saturating tail once the scenario shift is added (mean `heat_stress` 94→95 at
  x1.3) — stretching them further gains almost nothing.
- **Historically-cool months** (negative pre-shift anomaly) get pulled further cool
  by the same stretch *before* the fixed delta is added back, landing them lower on
  the sigmoid's steep, still-sensitive part — they lose more hazard than the hot
  months gain (mean risk 62.97→61.98, vs hot months' 78.94→79.70).
- Measured on the product panel: weighted net effect ≈ −0.14 risk points, matching
  the observed −0.139. This is a real property of the model, not an artefact — under
  baseline (nothing shifted), the same stretch has no downside, because the sigmoid's
  lower half is clipped at 0 regardless of how far a cool month is stretched, so
  baseline can only ever gain from added variance. Once a scenario shift is already
  applied, that asymmetry can reverse sign region-month by region-month.
- Consequence for citing the sensitivity figure: the "+X% per 10% variance" elasticity
  is scenario-dependent, not a single constant — it is positive and large for baseline,
  and can be flat or slightly negative for a scenario whose shift already dominates the
  hazard sigmoid. The portfolio-level +4.0%/10% figure is a mean across scenarios and
  should not be read as applying uniformly to every one of them.

All artifacts under `ml-service/artifacts/` (including `finance-report.json` and
`monte-carlo.json`) are current as of the table above — re-run in sequence any time the
CMIP6 ensemble, scenario logic, or exposure data changes:
`build_projections.py` -> `scenarios.py` -> `finance_report.py` -> `simulate.py`.
`experiments/variance_sensitivity.py` reads exposure from the committed finance report
so the sweep can run with the database down; it is also wired into `simulate.py`'s
`main()` against the live DB.

## Phase 7 — Pilot & packaging

## Phase 7 — Pilot & packaging
- [x] Dockerize the AI-engineering slice — DB (`db`), pipeline (`airflow`), and the
      FastAPI serving layer (`ml-api`, added 2026-08-19: `ml-service/Dockerfile`,
      verified end-to-end — build, run, /health + /index + /forecast all correct).
      1.33GB, kept separate from the 3.7GB Airflow image since serving needs none of
      training's deps (torch, shap, cdsapi, xarray).
- [ ] Dockerize the frontend (Next.js) — not this role's job, see scope note above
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

## Repo layout

(Actual, as of 2026-08-19 — supersedes the original planning sketch, which said
"app/" not "src/app/" and didn't have `airflow/` at all.)

Two halves that talk over REST, not a shared codebase: `src/` is the Next.js
app a user opens; `ml-service/` is the Python side that produces every number
`src/` displays, either live (FastAPI, for the forecast card) or as JSON
artifacts committed to the repo (everything else — the app reads
`ml-service/artifacts/*.json` straight off disk, see `src/lib/ml.ts`).

```
ClimaVEX/
├── src/                          Next.js 16 (App Router) frontend + API routes
│   ├── app/
│   │   ├── (dashboard)/            the pages: portfolio, regions/[id], model,
│   │   │                           financial, reports/[id] — one folder per page
│   │   └── api/                    route handlers the pages call: regions,
│   │                               regions/[id]/forecast (proxies FastAPI),
│   │                               portfolio, loans, alerts, reports, scenario
│   ├── components/
│   │   ├── dashboard/               charts and cards (ClimateScenarioChart,
│   │   │                            DroughtForecastCard, TrainingCurveChart, …)
│   │   ├── layout/                  Sidebar and page chrome
│   │   └── ui/                      generic building blocks
│   └── lib/
│       ├── ml.ts                    reads ml-service/artifacts/*.json — the
│       │                            ONE place that knows those file paths
│       ├── data.ts                  Prisma queries for live DB data
│       └── types.ts                 shared TS types, mirrors the JSON shapes
│                                    ml.ts reads and finance.py/scenarios.py write
│
├── prisma/                       schema.prisma (Postgres/PostGIS), migrations, seed.ts
│
├── ml-service/                   Python — data pipeline, models, financial engine
│   ├── ingest/                     fetches + parses each raw data source. One
│   │   │                           file per source, one parser per format:
│   │   ├── regions.py                the 18 monitored/training coordinates —
│   │   │                             the one file almost everything else imports
│   │   ├── sentinel2.py              NDVI via Copernicus Statistical API (SCL
│   │   │                             cloud/water masking lives here)
│   │   ├── era5.py / parse_era5.py   weather + soil moisture via CDS
│   │   │                             (soil normalization lives in parse_era5.py)
│   │   ├── soil_properties.py        real per-region wilting-point/field-
│   │   │                             capacity from SoilGrids + Saxton-Rawls
│   │   ├── cmip6.py / parse_cmip6.py 2030/2050 climate projections, ensemble
│   │   ├── modis.py / parse_modis.py NASA MODIS NDVI — unused fallback path,
│   │   │                             kept for reference, not in any runbook
│   │   ├── validate.py               plausible-range checks every writer runs
│   │   │                             values through before they reach Postgres
│   │   ├── write_snapshot.py         inserts ClimateSnapshot rows
│   │   ├── score_snapshot.py         scores the newest snapshot into RiskScore
│   │   ├── run_full_ingestion.py     the live weekly entry point (what Airflow
│   │   │                             actually schedules)
│   │   └── run_era5_ingestion.py     SUPERSEDED, kept for reference only — see
│   │                                 its own docstring, not in any runbook
│   ├── app/                        FastAPI service: /health, /index, /score,
│   │                               /forecast — the only part of ml-service that
│   │                               runs continuously rather than on a schedule
│   ├── experiments/                 evidence scripts a decision depends on —
│   │   │                            keep these, deleting one deletes the reason
│   │   │                            behind a design choice, not just a script:
│   │   ├── forecast_skill.py          why the model predicts soil moisture,
│   │   │                              not the risk level
│   │   ├── variance_change.py         why CMIP6's variability change is left
│   │   │                              unfitted (measured to be unmeasurable)
│   │   ├── variance_sensitivity.py    bounds that unfitted assumption's effect
│   │   │                              on VaR99
│   │   └── fit_soil_response.py       reproducible refit of scenarios.py's
│   │                                  SOIL_RESPONSE constant
│   ├── artifacts/                  every JSON/model file src/ or the DAGs read
│   │   │                           or write — see "Artifacts" below
│   ├── dataset.py                  panel assembly, climatology, the
│   │                                deterministic risk index, supervised windows
│   ├── build_history.py            reproducible 18-region multi-year backfill
│   │                                (calls ingest/sentinel2.py + ingest/era5.py)
│   ├── train_xgb.py                deployed drought-forecast model + TreeSHAP
│   ├── train_lstm.py               sequence-model comparison (PyTorch)
│   ├── validate_events.py          backtest against documented climate events,
│   │                                with a permutation significance test
│   ├── backfill_db.py              writes the computed risk index into Postgres
│   ├── build_projections.py        CMIP6 ensemble download + delta-change
│   │                                bias correction (excluded from the weekly DAG)
│   ├── scenarios.py                applies CMIP6 deltas, re-scores 2030/2050
│   ├── finance.py                  PD, premium, subsidy — pure functions, no I/O
│   ├── portfolio.py                assembles exposure + risk from Postgres
│   ├── finance_report.py           writes the financial artifact the app reads
│   ├── simulate.py                 correlated Monte Carlo portfolio loss
│   └── requirements.txt
│
├── airflow/
│   ├── Dockerfile                  bakes ml-service's deps + scripts into the
│   │                                Airflow image (see its own comments for
│   │                                two real bugs found and fixed here)
│   └── dags/
│       ├── climavex_ingestion_dag.py   weekly: run_full_ingestion.py
│       └── climavex_retraining_dag.py  weekly: the full Phase 4+5 runbook
│                                        except build_projections.py
│
├── docker-compose.yml             db, airflow-db, airflow services
├── reference/                     pitch deck PDF (gitignored, not in the repo)
├── PLAN.md                        the detailed build log — what, why, and what
│                                    it measured, phase by phase; read before
│                                    changing anything ml-service
└── README.md                      quick orientation + how to run it
```

**Artifacts (`ml-service/artifacts/`), what each one is and who reads it:**

| File | Written by | Read by |
|---|---|---|
| `history/sentinel2_ndvi.json`, `history/era5_monthly.json` | `build_history.py` | `dataset.py` |
| `soil_profiles.json` | `ingest/soil_properties.py` | `parse_era5.py` callers (`build_history.py`, `run_full_ingestion.py`) |
| `training_panel.csv` | `dataset.py` | every training/experiment script |
| `xgb-model.json`, `xgb-training-run.json` | `train_xgb.py` | FastAPI `app/main.py`, `src/app/(dashboard)/model` |
| `lstm-model.pt`, `lstm-training-run.json` | `train_lstm.py` | `src/app/(dashboard)/model` (comparison table) |
| `event-validation.json` | `validate_events.py` | `src/app/(dashboard)/model` |
| `projections/cmip6_deltas.json` | `build_projections.py` | `scenarios.py` |
| `scenario-projections.json` | `scenarios.py` | `src/app/api/scenario`, `ClimateScenarioChart` |
| `finance-report.json` | `finance_report.py` | `src/app/(dashboard)/financial` |
| `monte-carlo.json` | `simulate.py` | `src/app/(dashboard)/financial` |
| `variance-sensitivity.json` | `experiments/variance_sensitivity.py` | nowhere in the app yet — PLAN.md only |

**Run order matters** — each stage reads the previous stage's artifact, so running
out of order silently uses stale data rather than erroring. Full sequence:
`ingest/soil_properties.py` → `build_history.py` → `dataset.py` → `train_xgb.py`
→ `train_lstm.py` → `validate_events.py` → `backfill_db.py` → `build_projections.py`
→ `scenarios.py` → `finance_report.py` → `simulate.py`. The weekly retraining DAG
runs this same sequence minus `soil_properties.py` (static, re-run by hand) and
`build_projections.py` (multi-decade deltas, re-run by hand when the region/model/
horizon set changes).
