import { NextResponse } from "next/server";
import { getLoanCells } from "@/lib/data";

export async function GET() {
  const loans = await getLoanCells();
  return NextResponse.json({ loans });
}
