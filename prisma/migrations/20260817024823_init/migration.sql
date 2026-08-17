-- CreateEnum
CREATE TYPE "RegionType" AS ENUM ('FARM', 'DISTRICT', 'PORTFOLIO');

-- CreateEnum
CREATE TYPE "AlertSeverity" AS ENUM ('WARNING', 'CRITICAL');

-- CreateTable
CREATE TABLE "regions" (
    "id" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "type" "RegionType" NOT NULL,
    "crop" TEXT NOT NULL,
    "areaHa" DOUBLE PRECISION NOT NULL,
    "country" TEXT NOT NULL,
    "district" TEXT NOT NULL,
    "lat" DOUBLE PRECISION NOT NULL,
    "lng" DOUBLE PRECISION NOT NULL,
    "farmerName" TEXT,
    "loansCount" INTEGER NOT NULL,
    "exposureTry" DOUBLE PRECISION NOT NULL,
    "expectedClimateImpactTry" DOUBLE PRECISION NOT NULL,
    "capitalBufferTry" DOUBLE PRECISION NOT NULL,
    "interpretation" TEXT NOT NULL,
    "recommendedAction" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "regions_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "risk_scores" (
    "id" TEXT NOT NULL,
    "regionId" TEXT NOT NULL,
    "score" INTEGER NOT NULL,
    "level" INTEGER NOT NULL,
    "drought" INTEGER NOT NULL,
    "flood" INTEGER NOT NULL,
    "soil" INTEGER NOT NULL,
    "yieldRisk" INTEGER NOT NULL,
    "recordedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "risk_scores_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "climate_snapshots" (
    "id" TEXT NOT NULL,
    "regionId" TEXT NOT NULL,
    "rainfallMm" DOUBLE PRECISION NOT NULL,
    "temperatureC" DOUBLE PRECISION NOT NULL,
    "soilMoisturePct" DOUBLE PRECISION NOT NULL,
    "vegetationIndex" DOUBLE PRECISION NOT NULL,
    "droughtIndex" INTEGER NOT NULL,
    "floodExposure" INTEGER NOT NULL,
    "recordedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "climate_snapshots_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "alerts" (
    "id" TEXT NOT NULL,
    "regionId" TEXT NOT NULL,
    "severity" "AlertSeverity" NOT NULL,
    "title" TEXT NOT NULL,
    "description" TEXT NOT NULL,
    "affectedLoans" INTEGER NOT NULL,
    "clusterExposureTry" DOUBLE PRECISION NOT NULL,
    "stressTestNote" TEXT NOT NULL,
    "defaultRiskIncreaseMinPct" INTEGER NOT NULL,
    "defaultRiskIncreaseMaxPct" INTEGER NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "alerts_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "loans" (
    "id" TEXT NOT NULL,
    "regionId" TEXT NOT NULL,
    "riskLevel" INTEGER NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "loans_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "reports" (
    "id" TEXT NOT NULL,
    "regionId" TEXT NOT NULL,
    "title" TEXT NOT NULL,
    "preparedFor" TEXT NOT NULL,
    "generatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "reports_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "scenario_points" (
    "id" TEXT NOT NULL,
    "month" INTEGER NOT NULL,
    "baseline" DOUBLE PRECISION NOT NULL,
    "drySeasonStress" DOUBLE PRECISION NOT NULL,
    "floodShock" DOUBLE PRECISION NOT NULL,
    "mitigation" DOUBLE PRECISION NOT NULL,

    CONSTRAINT "scenario_points_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "risk_scores_regionId_recordedAt_idx" ON "risk_scores"("regionId", "recordedAt");

-- CreateIndex
CREATE INDEX "climate_snapshots_regionId_recordedAt_idx" ON "climate_snapshots"("regionId", "recordedAt");

-- CreateIndex
CREATE UNIQUE INDEX "scenario_points_month_key" ON "scenario_points"("month");

-- AddForeignKey
ALTER TABLE "risk_scores" ADD CONSTRAINT "risk_scores_regionId_fkey" FOREIGN KEY ("regionId") REFERENCES "regions"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "climate_snapshots" ADD CONSTRAINT "climate_snapshots_regionId_fkey" FOREIGN KEY ("regionId") REFERENCES "regions"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "alerts" ADD CONSTRAINT "alerts_regionId_fkey" FOREIGN KEY ("regionId") REFERENCES "regions"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "loans" ADD CONSTRAINT "loans_regionId_fkey" FOREIGN KEY ("regionId") REFERENCES "regions"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "reports" ADD CONSTRAINT "reports_regionId_fkey" FOREIGN KEY ("regionId") REFERENCES "regions"("id") ON DELETE CASCADE ON UPDATE CASCADE;
