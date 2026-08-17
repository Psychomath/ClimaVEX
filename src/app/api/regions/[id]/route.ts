import { NextResponse } from "next/server";
import { getRegion } from "@/lib/data";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const region = await getRegion(id);
  if (!region) {
    return NextResponse.json({ error: "Region not found" }, { status: 404 });
  }
  return NextResponse.json({ region });
}
