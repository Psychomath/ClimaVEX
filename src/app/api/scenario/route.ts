import { NextResponse } from "next/server";
import { getScenarioProjections } from "@/lib/ml";

/** CMIP6-projected monthly climate risk per region, for 2030 and 2050 under
 * SSP2-4.5 and SSP5-8.5.
 *
 * Superseded the seeded `scenario_points` table (Phase 5): that held four
 * hand-picked curves — baseline / dry-season / flood-shock / mitigation — with
 * no model behind them. These come from real MPI-ESM1-2-LR output,
 * bias-corrected against the observed record. `regionId` "portfolio" is the
 * exposure-weighted aggregate across the monitored regions. */
export async function GET() {
  const projections = await getScenarioProjections();

  if (!projections) {
    return NextResponse.json(
      { error: "No scenario projections found — run `python scenarios.py` in ml-service/." },
      { status: 503 },
    );
  }

  return NextResponse.json(projections);
}
