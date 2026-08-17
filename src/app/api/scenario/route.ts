import { NextResponse } from "next/server";
import { getScenarioData } from "@/lib/data";

export async function GET() {
  const scenario = await getScenarioData();
  return NextResponse.json({ scenario });
}
