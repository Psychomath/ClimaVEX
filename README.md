# ClimaVex

AI-powered agricultural climate-risk platform — TEKNOFEST 2026 Financial
Technologies Competition, Team **Shahdeniz BHOS** (Team ID 882250).

Turns satellite, weather, and soil data into a 5-level risk score that banks,
insurers, and public agencies can plug directly into credit, insurance
pricing, and subsidy decisions. See [`PLAN.md`](PLAN.md) for the full build
roadmap and what's done vs. still open.

Status: real Postgres backend (Prisma), live Sentinel-2/ERA5/MODIS/CMIP6
data ingestion, and a scheduled Airflow pipeline are all built and verified
working — see `PLAN.md` for exactly what's done vs. still open per phase
(currently mid Phase 4: AI risk modeling).

## Running it

```bash
docker compose up -d db   # starts local Postgres — required, the app reads from it
pnpm install               # first time only
pnpm dev                   # start the dev server → http://localhost:3000
```

Other scripts: `pnpm build` (production build), `pnpm start` (run a built
app), `pnpm lint` (ESLint), `pnpm db:studio` (browse the DB), `pnpm db:seed`
(reload seed data).

The Python ML/ingestion service (`ml-service/`) and the Airflow scheduler
(`airflow/`, `docker compose up -d airflow`) are separate — see `PLAN.md`
Phase 3/4 for how to run those.

A detailed, structured breakdown of the file layout will go here once we
write it together — not yet.
