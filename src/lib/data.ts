// The real, DB-backed data-access layer (Phase 2). Every function here is
// async and queries Postgres via Prisma — this is what pages should import
// from now. `mock-data.ts` still exists, but only as the seed source
// (`prisma/seed.ts` loads it into the DB); nothing at runtime reads it anymore.

import type { Prisma } from "@prisma/client";
import { prisma } from "./db";
import type {
  ClimaReport,
  EntityType,
  LoanCell,
  PortfolioAlert,
  PortfolioSummary,
  Region,
  RiskLevel,
  ScenarioPoint,
} from "./types";
import { ORG_NAME } from "./demo-content";

const regionInclude = {
  riskScores: { orderBy: { recordedAt: "desc" as const }, take: 1 },
  climateSnapshots: { orderBy: { recordedAt: "desc" as const }, take: 1 },
} satisfies Prisma.RegionInclude;

type RegionRow = Prisma.RegionGetPayload<{ include: typeof regionInclude }>;

function toRegion(row: RegionRow): Region {
  const rs = row.riskScores[0];
  const cs = row.climateSnapshots[0];

  return {
    id: row.id,
    name: row.name,
    type: row.type.toLowerCase() as EntityType,
    crop: row.crop,
    areaHa: row.areaHa,
    country: row.country,
    district: row.district,
    lat: row.lat,
    lng: row.lng,
    riskScore: rs?.score ?? 0,
    riskLevel: (rs?.level ?? 1) as RiskLevel,
    subScores: {
      drought: rs?.drought ?? 0,
      flood: rs?.flood ?? 0,
      soil: rs?.soil ?? 0,
      yield: rs?.yieldRisk ?? 0,
    },
    climate: {
      rainfallMm: cs?.rainfallMm ?? 0,
      temperatureC: cs?.temperatureC ?? 0,
      soilMoisturePct: cs?.soilMoisturePct ?? 0,
      vegetationIndex: cs?.vegetationIndex ?? 0,
      droughtIndex: cs?.droughtIndex ?? 0,
      floodExposure: cs?.floodExposure ?? 0,
    },
    lastSnapshot: (cs?.recordedAt ?? row.updatedAt).toISOString().slice(0, 10),
    farmerName: row.farmerName ?? undefined,
    loansCount: row.loansCount,
    exposureTry: row.exposureTry,
    expectedClimateImpactTry: row.expectedClimateImpactTry,
    capitalBufferTry: row.capitalBufferTry,
    interpretation: row.interpretation,
    recommendedAction: row.recommendedAction,
  };
}

export async function getRegions(): Promise<Region[]> {
  const rows = await prisma.region.findMany({ include: regionInclude, orderBy: { name: "asc" } });
  return rows.map(toRegion);
}

export async function getRegion(id: string): Promise<Region | undefined> {
  const row = await prisma.region.findUnique({ where: { id }, include: regionInclude });
  return row ? toRegion(row) : undefined;
}

export async function getPortfolioSummary(): Promise<PortfolioSummary> {
  const regions = await getRegions();
  const totalExposureTry = regions.reduce((sum, r) => sum + r.exposureTry, 0);
  const weightedRisk =
    totalExposureTry > 0
      ? regions.reduce((sum, r) => sum + r.riskScore * r.exposureTry, 0) / totalExposureTry
      : 0;
  const totalLoans = await prisma.loan.count();

  return {
    totalExposureTry,
    weightedRisk: Math.round(weightedRisk * 10) / 10,
    regionsMonitored: regions.length,
    highRiskRegions: regions.filter((r) => r.riskLevel >= 4).length,
    totalLoans,
    orgName: ORG_NAME,
  };
}

export async function getAlerts(): Promise<PortfolioAlert[]> {
  const rows = await prisma.alert.findMany({ orderBy: { createdAt: "desc" } });
  return rows.map((a) => ({
    id: a.id,
    severity: a.severity.toLowerCase() as PortfolioAlert["severity"],
    title: a.title,
    description: a.description,
    regionId: a.regionId,
    affectedLoans: a.affectedLoans,
    clusterExposureTry: a.clusterExposureTry,
    stressTestNote: a.stressTestNote,
    defaultRiskIncreasePct: [a.defaultRiskIncreaseMinPct, a.defaultRiskIncreaseMaxPct],
    timestamp: a.createdAt.toISOString(),
  }));
}

export async function getLoanCells(): Promise<LoanCell[]> {
  const rows = await prisma.loan.findMany({ orderBy: { createdAt: "asc" } });
  return rows.map((l) => ({ id: l.id, regionId: l.regionId, riskLevel: l.riskLevel as RiskLevel }));
}

export async function getScenarioData(): Promise<ScenarioPoint[]> {
  const rows = await prisma.scenarioPoint.findMany({ orderBy: { month: "asc" } });
  return rows.map((s) => ({
    month: s.month,
    baseline: s.baseline,
    drySeasonStress: s.drySeasonStress,
    floodShock: s.floodShock,
    mitigation: s.mitigation,
  }));
}

export async function getReports(): Promise<ClimaReport[]> {
  const rows = await prisma.report.findMany({ orderBy: { generatedAt: "desc" } });
  return rows.map(toReport);
}

export async function getReport(id: string): Promise<ClimaReport | undefined> {
  const row = await prisma.report.findUnique({ where: { id } });
  return row ? toReport(row) : undefined;
}

function toReport(row: {
  id: string;
  regionId: string;
  title: string;
  preparedFor: string;
  generatedAt: Date;
}): ClimaReport {
  return {
    id: row.id,
    regionId: row.regionId,
    title: row.title,
    preparedFor: row.preparedFor,
    generatedAt: row.generatedAt.toISOString().slice(0, 10),
  };
}
