import { NextResponse } from "next/server";
import { getRegionForecast } from "@/lib/ml";

/** One-month-ahead soil-moisture forecast for a region, with SHAP attributions.
 *
 * Proxied through the Next.js API rather than letting clients call the ML
 * service directly: the service is an internal component with no auth of its
 * own and shouldn't be reachable from a browser. 503 rather than 404 when it's
 * unreachable — the region exists, the forecast is temporarily unavailable. */
export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const forecast = await getRegionForecast(id);

  if (!forecast) {
    return NextResponse.json(
      { error: "Forecast unavailable — the ML service may be down or the region has no recent history." },
      { status: 503 },
    );
  }

  return NextResponse.json(forecast);
}
