# ClimaVex

AI-powered agricultural climate-risk platform — TEKNOFEST 2026 Financial
Technologies Competition, Team **Shahdeniz BHOS** (Team ID 882250).

Turns satellite, weather, and soil data into a 5-level risk score that banks,
insurers, and public agencies can plug directly into credit, insurance
pricing, and subsidy decisions. See [`PLAN.md`](PLAN.md) for the full build
roadmap and what's done vs. still open.

This is currently the **MVP frontend**: a working Next.js dashboard built
against realistic mock data (no backend/database yet — see `PLAN.md` Phase 2+).

## Running it

```bash
pnpm install   # first time only
pnpm dev       # start the dev server → http://localhost:3000
```

Other scripts: `pnpm build` (production build), `pnpm start` (run a built
app), `pnpm lint` (ESLint).

A detailed, structured breakdown of the file layout will go here once we
write it together — not yet.
