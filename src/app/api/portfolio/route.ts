import { NextResponse } from "next/server";
import { getPortfolioSummary } from "@/lib/data";

export async function GET() {
  const portfolio = await getPortfolioSummary();
  return NextResponse.json({ portfolio });
}
