// Loads the deck-derived mock data (src/lib/mock-data.ts) into Postgres.
// Run with: pnpm db:seed  (or automatically via `prisma migrate reset`)

import "dotenv/config";
import { PrismaPg } from "@prisma/adapter-pg";
import { PrismaClient } from "@prisma/client";
import { ALERTS, LOAN_CELLS, REGIONS, REPORTS, SCENARIO_DATA } from "../src/lib/mock-data";

const adapter = new PrismaPg({ connectionString: process.env.DATABASE_URL });
const prisma = new PrismaClient({ adapter });

async function main() {
  console.log("Seeding ClimaVex database...");

  // Clear existing data (idempotent re-seeds during development).
  await prisma.loan.deleteMany();
  await prisma.alert.deleteMany();
  await prisma.report.deleteMany();
  await prisma.riskScore.deleteMany();
  await prisma.climateSnapshot.deleteMany();
  await prisma.scenarioPoint.deleteMany();
  await prisma.region.deleteMany();

  for (const region of REGIONS) {
    await prisma.region.create({
      data: {
        id: region.id,
        name: region.name,
        type: region.type.toUpperCase() as "FARM" | "DISTRICT" | "PORTFOLIO",
        crop: region.crop,
        areaHa: region.areaHa,
        country: region.country,
        district: region.district,
        lat: region.lat,
        lng: region.lng,
        farmerName: region.farmerName,
        loansCount: region.loansCount,
        exposureTry: region.exposureTry,
        expectedClimateImpactTry: region.expectedClimateImpactTry,
        capitalBufferTry: region.capitalBufferTry,
        interpretation: region.interpretation,
        recommendedAction: region.recommendedAction,
        riskScores: {
          create: {
            score: region.riskScore,
            level: region.riskLevel,
            drought: region.subScores.drought,
            flood: region.subScores.flood,
            soil: region.subScores.soil,
            yieldRisk: region.subScores.yield,
            recordedAt: new Date(region.lastSnapshot),
          },
        },
        climateSnapshots: {
          create: {
            rainfallMm: region.climate.rainfallMm,
            temperatureC: region.climate.temperatureC,
            soilMoisturePct: region.climate.soilMoisturePct,
            vegetationIndex: region.climate.vegetationIndex,
            droughtIndex: region.climate.droughtIndex,
            floodExposure: region.climate.floodExposure,
            recordedAt: new Date(region.lastSnapshot),
          },
        },
      },
    });
  }
  console.log(`  ${REGIONS.length} regions (+ risk scores, climate snapshots)`);

  for (const alert of ALERTS) {
    await prisma.alert.create({
      data: {
        id: alert.id,
        regionId: alert.regionId,
        severity: alert.severity.toUpperCase() as "WARNING" | "CRITICAL",
        title: alert.title,
        description: alert.description,
        affectedLoans: alert.affectedLoans,
        clusterExposureTry: alert.clusterExposureTry,
        stressTestNote: alert.stressTestNote,
        defaultRiskIncreaseMinPct: alert.defaultRiskIncreasePct[0],
        defaultRiskIncreaseMaxPct: alert.defaultRiskIncreasePct[1],
        createdAt: new Date(alert.timestamp),
      },
    });
  }
  console.log(`  ${ALERTS.length} alerts`);

  await prisma.loan.createMany({
    data: LOAN_CELLS.map((cell) => ({
      id: cell.id,
      regionId: cell.regionId,
      riskLevel: cell.riskLevel,
    })),
  });
  console.log(`  ${LOAN_CELLS.length} loans`);

  await prisma.scenarioPoint.createMany({
    data: SCENARIO_DATA.map((point) => ({
      month: point.month,
      baseline: point.baseline,
      drySeasonStress: point.drySeasonStress,
      floodShock: point.floodShock,
      mitigation: point.mitigation,
    })),
  });
  console.log(`  ${SCENARIO_DATA.length} scenario points`);

  for (const report of REPORTS) {
    await prisma.report.create({
      data: {
        id: report.id,
        regionId: report.regionId,
        title: report.title,
        preparedFor: report.preparedFor,
        generatedAt: new Date(report.generatedAt),
      },
    });
  }
  console.log(`  ${REPORTS.length} reports`);

  console.log("Seed complete.");
}

main()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
