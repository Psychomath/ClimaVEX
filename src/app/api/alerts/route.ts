import { NextResponse } from "next/server";
import { getAlerts } from "@/lib/data";

export async function GET() {
  const alerts = await getAlerts();
  return NextResponse.json({ alerts });
}
