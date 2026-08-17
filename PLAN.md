# ClimaVex — Build Plan

Source: `reference/ClimaVex.pptx.pdf` (TEKNOFEST 2026 Finansal Teknolojiler Yarışması, Team Shahdeniz BHOS).
This file is the working to-do list. Check items off as we go. See [`README.md`](README.md)
for the file-structure guide and how to run the app.

## START HERE (read this first, in a new session)

**Status as of 2026-08-18**: Phases 0–3 fully done. Phase 4 has real, working progress
(not synthetic) but is not finished. Phases 5–7 not started. Full detail for every phase
is below this section — read that before doing new work, don't just skim this summary.

| Phase | Status |
|---|---|
| 0 — Project setup | ✅ Done |
| 1 — MVP UI | ✅ Done |
| 2 — Backend & data model | ✅ Done |
| 3 — Data ingestion (Sentinel-2, ERA5, MODIS, CMIP6, Airflow) | ✅ Done |
| 4 — AI risk modeling | 🟡 Real historical training done (75.4%±7.1% CV accuracy); LSTM, SHAP, larger dataset, and wiring the model into the live app's actual risk scores are NOT done |
| 5 — Financial integration | ⬜ Not started |
| 6 — Test & validate | ⬜ Not started |
| 7 — Pilot & packaging | ⬜ Not started |

**Immediate next steps, in order of what's most blocking**: see Phase 4's remaining
checklist for the 5 open items there; the most consequential is wiring the trained
model's output into the app's actual displayed risk scores (right now the dashboard
still shows the deck's original seeded numbers, not the model's predictions).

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
  `pip install -r ml-service/requirements.txt` there if it's missing.
- One never-explained file sits in the repo root: `_...#882250.pdf` (long space-padded
  filename). Untouched all project long because Sahil never said what it is — don't
  move, delete, or read it without asking first.
- Sahil is a complete ML beginner using this project to learn ML as a field — if
  continuing Phase 4 work, default to explaining concepts and reasoning as you go
  (per his explicit request), not just executing silently, unless he says otherwise.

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
- [ ] Soil & land-use data ingestion — source still unspecified by the deck; the obvious
      free option (ISRIC SoilGrids) was confirmed down (direct connection test timed out,
      matches their own status page). **Explicitly deferred by Sahil's decision**
      (2026-08-17) rather than force a workaround. Would also let us replace
      `parse_era5.py`'s generic wilting-point/field-capacity constants with real
      soil-type-specific values.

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
- [x] **Trained on real historical data (2026-08-18)** — walked through as a teaching
      session for Sahil (complete ML beginner, wants ML as a career field), narrated step
      by step rather than just executed. Real dataset built from backfilled history, not
      the live-snapshot data Phase 3 ingests day-to-day:
  - `ingest/sentinel2.py`'s new `get_ndvi_history()`: one Statistical API call per region
    with `aggregationInterval: P1M` returns many months in a single request instead of
    one call per month — 19 real monthly NDVI readings x 6 regions in 6 total API calls.
  - `ingest/era5.py`'s new `request_region_history()` + `ingest/parse_era5.py`'s
    `parse_era5_history()`: same batching idea for CDS — one request per region covering
    a full year+ (list of months/years), sampling one representative day per month (the
    15th) rather than every day, an explicit precision-for-speed tradeoff. Real finding
    along the way: CDS silently drops unavailable future months from a cross-product
    year x month request rather than erroring — caught by inspecting the actual response,
    not by trusting "no exception was raised."
  - `build_real_dataset.py`: merges the two histories into 114 real monthly samples
    (6 regions, Jan 2025-Jul 2026) and derives `risk_level` labels via the same weighted
    formula as the synthetic run — **features are real, labels are still engineered**
    (real historical loan/loss outcomes aren't available), a distinction called out
    explicitly to Sahil before writing any code, and again in the shipped metrics JSON's
    `note` field and the `/model` page banner.
  - `train_real.py`: same XGBoost setup as `train.py`, shallower (`max_depth=3` vs 4,
    `reg_lambda=3.0`, `min_child_weight=3`) given ~90 training rows vs. 3200 synthetic ones.
  - **Real debugging arc, each one a genuine methodology lesson, not just a code bug**:
    1. First run: **100% validation accuracy** — looked great, was actually **label
       leakage** (the label formula's inputs were the same features fed to the model, so
       there was nothing genuinely uncertain to learn). Root-caused by comparing against
       the synthetic run's deliberate label noise, which this real version had omitted.
       Fixed: added the same `N(0, 6)` noise to the label formula, seeded for
       reproducibility.
    2. Next run: 82.6% accuracy, `best_iteration=0` — inspected the actual per-round
       train/val loss and accuracy numbers (not just the final summary) and found the
       early-stopping metric (`merror`, accuracy-based) had stopped after round 1 purely
       off a lucky argmax on a 23-sample validation set, while validation *loss* kept
       improving for 15+ more rounds. Fixed: reordered `eval_metric` so `mlogloss` (a
       smoother, less sample-size-sensitive signal) drives early stopping instead.
    3. Next run: `best_iteration=99` (ran the full 100 rounds), accuracy dropped to
       69.6% — train accuracy 96% vs. validation 70%, textbook overfitting, exactly the
       concept explained to Sahil *before* any training began. Root cause: a single
       23-sample validation split is too small/noisy to trust for *any* early-stopping
       metric, not a wrong-metric problem. Fixed properly, not by further hyperparameter
       guessing: added real 5-fold stratified cross-validation (`cross_validate()`,
       `sklearn.StratifiedKFold`) as the actual reported metric.
  - **Final, honest result: 75.4% mean accuracy ± 7.1% std across 5 folds** (individual
    folds: 65.2%–87.0%). That spread is reported as a first-class number, not hidden —
    it's the real uncertainty in an estimate built from only 114 samples. This is the
    number that should be trusted, not any single train/val split's accuracy (which
    ranged from 69.6% to 100% across attempts, depending on how the model happened to be
    evaluated, not on how good it actually was).
  - **Real, structural data gap found, not fixable in code**: `risk_level` 1 (very low)
    and 5 (very high) have **zero examples** in this 19-month window — Karaman's drought
    index sits in a narrow real range that never produced those labels. Surfaced
    prominently: console warning during training, `missingClasses` field in the saved
    metrics, and a red banner on the `/model` page. Needs more regions and/or a longer
    time window (or a period that included a genuine extreme event), not a modeling fix.
  - **Wired into the dashboard**: `src/lib/ml.ts` now prefers `real-training-run.json`
    over the synthetic `latest-training-run.json` when both exist; `/model` page shows
    the cross-validation fold breakdown as its own card (labeled "the trustworthy
    accuracy estimate"), a missing-classes warning banner, and relabels the illustrative
    single-split curves as visualization-only, pointing back at the CV number for the
    metric that actually generalizes. Verified live in-browser.
- [ ] Feature engineering from a larger real dataset (more regions and/or longer time
      window — would also help fill the missing risk_level 1/5 classes)
- [ ] LSTM model: spatio-temporal risk sequence modeling (not started — XGBoost only so far)
- [ ] SHAP explainability outputs surfaced in API/report
- [ ] Model validation against historical events; retraining loop (Airflow, weekly cadence)
- [ ] Wire `real-model.json`/the FastAPI `/score` endpoint into the live app's actual risk
      scores (still reads from Postgres, seeded from the deck's numbers) — real Phase 5
      territory once labels are trustworthy enough to act on financially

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

## Repo layout (actual, as of this writing — supersedes the original planning
## sketch, which said "app/" not "src/app/" and didn't have airflow/ at all)
```
ClimaVEX/
├── src/app/             # Next.js 16 frontend (App Router) + API routes
├── prisma/              # Prisma schema + migrations
├── ml-service/
│   ├── ingest/           # Sentinel-2, ERA5, CMIP6, MODIS ingestion + validation
│   ├── app/               # FastAPI service (/health, /score)
│   └── train.py           # XGBoost training (synthetic data, Phase 4 proof-of-concept)
├── airflow/
│   ├── Dockerfile
│   └── dags/              # climavex_weekly_ingestion DAG
├── docker-compose.yml    # db, airflow-db, airflow services
├── reference/            # pitch deck PDF (gitignored, not in the repo)
├── PLAN.md
└── README.md
```
