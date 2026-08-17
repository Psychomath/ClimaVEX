import { riskLevelFromScore } from "./risk";
import type {
  ActivityItem,
  ClimaReport,
  LoanCell,
  PortfolioAlert,
  PortfolioSummary,
  Region,
  ScenarioPoint,
} from "./types";

// Seed data modeled on the ClimaVex TEKNOFEST 2026 pitch deck (Shahdeniz BHOS,
// Team ID 882250). Coordinates are approximate real-world locations for the
// named districts; financial/risk figures follow the deck's example screens.

export const ORG_NAME = "Anatolian Agricultural Finance Group";

export const REGIONS: Region[] = [
  {
    id: "karaman-mustafa-demir-wheat",
    name: "Mustafa Demir Wheat Farm",
    type: "farm",
    crop: "Winter wheat",
    areaHa: 180,
    country: "Turkey",
    district: "Karaman",
    lat: 37.1759,
    lng: 33.2287,
    riskScore: 64,
    riskLevel: riskLevelFromScore(64),
    subScores: { drought: 91, flood: 7, soil: 79, yield: 65 },
    climate: {
      rainfallMm: 198,
      temperatureC: 24.1,
      soilMoisturePct: 68,
      vegetationIndex: 0.24,
      droughtIndex: 91,
      floodExposure: 7,
    },
    lastSnapshot: "2026-04-01",
    farmerName: "Mustafa Demir",
    loansCount: 12,
    exposureTry: 6_400_000,
    expectedClimateImpactTry: 940_000,
    capitalBufferTry: 1_200_000,
    interpretation:
      "At 64.0, this farm shows elevated drought sensitivity driven by a sustained NDVI decline across the Karaman wheat cluster. Soil moisture is holding but trending down; yield resilience is moderate.",
    recommendedAction:
      "Require drought stress-test review before new disbursement; flag for enhanced monitoring; consider adjusted repayment scheduling around harvest risk.",
  },
  {
    id: "antalya-greenhouse-region",
    name: "Antalya Greenhouse Region",
    type: "farm",
    crop: "Greenhouse vegetables",
    areaHa: 82_000,
    country: "Turkey",
    district: "Antalya",
    lat: 36.8969,
    lng: 30.7133,
    riskScore: 50,
    riskLevel: riskLevelFromScore(50),
    subScores: { drought: 60, flood: 88, soil: 34, yield: 41 },
    climate: {
      rainfallMm: 232,
      temperatureC: 22.4,
      soilMoisturePct: 91,
      vegetationIndex: 0.3,
      droughtIndex: 60,
      floodExposure: 88,
    },
    lastSnapshot: "2026-04-01",
    loansCount: 46,
    exposureTry: 21_800_000,
    expectedClimateImpactTry: 2_150_000,
    capitalBufferTry: 3_400_000,
    interpretation:
      "At 50.0, this region shows manageable but material climate sensitivity, driven primarily by elevated flood exposure in low-lying greenhouse clusters near the coast.",
    recommendedAction:
      "Maintain lending eligibility with enhanced monitoring; review irrigation and drainage resilience; adjust insurance coverage or loan covenants where flood exposure exceeds 80.",
  },
  {
    id: "izmir-olive-farms",
    name: "İzmir Olive Farms",
    type: "farm",
    crop: "Olives",
    areaHa: 124_000,
    country: "Turkey",
    district: "İzmir",
    lat: 38.4237,
    lng: 27.1428,
    riskScore: 15,
    riskLevel: riskLevelFromScore(15),
    subScores: { drought: 22, flood: 4, soil: 12, yield: 18 },
    climate: {
      rainfallMm: 610,
      temperatureC: 17.8,
      soilMoisturePct: 74,
      vegetationIndex: 0.61,
      droughtIndex: 22,
      floodExposure: 4,
    },
    lastSnapshot: "2026-04-01",
    loansCount: 58,
    exposureTry: 14_600_000,
    expectedClimateImpactTry: 310_000,
    capitalBufferTry: 900_000,
    interpretation:
      "At 15.0, this region is in strong standing — stable soil moisture, healthy vegetation index, and low drought/flood exposure across the olive belt.",
    recommendedAction:
      "Standard monitoring cadence is sufficient; eligible for preferential pricing tiers and expanded credit lines.",
  },
  {
    id: "konya-wheat-district",
    name: "Konya Wheat District",
    type: "district",
    crop: "Winter wheat",
    areaHa: 245_000,
    country: "Turkey",
    district: "Konya",
    lat: 37.8746,
    lng: 32.4932,
    riskScore: 44,
    riskLevel: riskLevelFromScore(44),
    subScores: { drought: 58, flood: 11, soil: 47, yield: 39 },
    climate: {
      rainfallMm: 315,
      temperatureC: 20.9,
      soilMoisturePct: 55,
      vegetationIndex: 0.41,
      droughtIndex: 58,
      floodExposure: 11,
    },
    lastSnapshot: "2026-04-01",
    loansCount: 97,
    exposureTry: 38_500_000,
    expectedClimateImpactTry: 3_900_000,
    capitalBufferTry: 5_100_000,
    interpretation:
      "At 44.0, the district shows moderate drought pressure typical of Central Anatolian wheat belts; soil moisture is a watch item heading into the summer window.",
    recommendedAction:
      "Continue standard monitoring; flag sub-clusters that cross drought index 70 for individual stress testing.",
  },
  {
    id: "sanliurfa-cotton-zone",
    name: "Şanlıurfa Cotton Zone",
    type: "district",
    crop: "Irrigated cotton",
    areaHa: 108_000,
    country: "Turkey",
    district: "Şanlıurfa",
    lat: 37.1591,
    lng: 38.7969,
    riskScore: 73,
    riskLevel: riskLevelFromScore(73),
    subScores: { drought: 84, flood: 15, soil: 71, yield: 69 },
    climate: {
      rainfallMm: 142,
      temperatureC: 27.6,
      soilMoisturePct: 39,
      vegetationIndex: 0.19,
      droughtIndex: 84,
      floodExposure: 15,
    },
    lastSnapshot: "2026-04-01",
    loansCount: 64,
    exposureTry: 33_200_000,
    expectedClimateImpactTry: 5_600_000,
    capitalBufferTry: 4_800_000,
    interpretation:
      "At 73.0, this GAP-region cotton zone shows high drought sensitivity from irrigation-water stress; soil degradation indicators are trending unfavorably.",
    recommendedAction:
      "Require enhanced due diligence on new disbursements; recommend climate-adjusted insurance premiums; escalate to risk committee for portfolio-level review.",
  },
  {
    id: "central-anatolia-mixed-portfolio",
    name: "Central Anatolia Mixed Portfolio",
    type: "portfolio",
    crop: "Mixed cereals, pulses & irrigated crops",
    areaHa: 670_000,
    country: "Turkey",
    district: "Central Anatolia",
    lat: 39.3,
    lng: 34.2,
    riskScore: 44,
    riskLevel: riskLevelFromScore(44),
    subScores: { drought: 53, flood: 18, soil: 44, yield: 42 },
    climate: {
      rainfallMm: 288,
      temperatureC: 19.6,
      soilMoisturePct: 58,
      vegetationIndex: 0.38,
      droughtIndex: 53,
      floodExposure: 18,
    },
    lastSnapshot: "2026-04-01",
    loansCount: 63,
    exposureTry: 32_800_000,
    expectedClimateImpactTry: 2_950_000,
    capitalBufferTry: 4_400_000,
    interpretation:
      "At 44.0, this blended portfolio spans multiple crop types and microclimates; risk is concentrated in the drought-exposed cereal sub-clusters.",
    recommendedAction:
      "Diversification is limiting downside; continue standard monitoring with quarterly re-scoring.",
  },
];

export const PORTFOLIO_SUMMARY: PortfolioSummary = {
  totalExposureTry: 147_300_000,
  weightedRisk: 47.9,
  regionsMonitored: REGIONS.length,
  highRiskRegions: REGIONS.filter((r) => r.riskLevel >= 4).length,
  totalLoans: 340,
  orgName: ORG_NAME,
};

export const ALERTS: PortfolioAlert[] = [
  {
    id: "alert-karaman-ndvi",
    severity: "critical",
    title: "Karaman buğday kümesinde NDVI düşüşü",
    description:
      "Son uydu bitki örtüsü göstergesi Karaman buğday kredi kümesinde keskin NDVI düşüşü gösteriyor. Yeni kullanım öncesinde stres testi incelemesi önerilir.",
    regionId: "karaman-mustafa-demir-wheat",
    affectedLoans: 12,
    clusterExposureTry: 6_400_000,
    stressTestNote:
      "2012 seviyesinde kuraklık stres testi — Karaman kümesi tekrar kuraklık stresi altında işaretlendi.",
    defaultRiskIncreasePct: [22, 29],
    timestamp: "2026-04-01T14:00:00+03:00",
  },
  {
    id: "alert-sanliurfa-soil",
    severity: "warning",
    title: "Şanlıurfa pamuk bölgesinde toprak nem düşüşü",
    description:
      "İrrigasyon suyu stresine bağlı toprak nemi son 30 günde %12 geriledi. Sigorta priminin gözden geçirilmesi önerilir.",
    regionId: "sanliurfa-cotton-zone",
    affectedLoans: 9,
    clusterExposureTry: 4_100_000,
    stressTestNote: "Mevsimsel kuraklık senaryosu altında temerrüt baskısı izleniyor.",
    defaultRiskIncreasePct: [8, 14],
    timestamp: "2026-03-29T09:20:00+03:00",
  },
];

// 340 loans distributed across the six monitored clusters, colored by that
// cluster's risk level with a touch of per-cell jitter so the heat map reads
// like real loan-level variance rather than one flat color per region.
export const LOAN_CELLS: LoanCell[] = (() => {
  const cells: LoanCell[] = [];
  let n = 0;
  for (const region of REGIONS) {
    for (let i = 0; i < region.loansCount; i++) {
      n += 1;
      const jitter = (i * 7 + region.name.length) % 10;
      let level = region.riskLevel;
      if (jitter === 0 && level < 5) level = ((level + 1) as typeof level);
      if (jitter === 9 && level > 1) level = ((level - 1) as typeof level);
      cells.push({ id: `loan-${n}`, regionId: region.id, riskLevel: level });
    }
  }
  return cells;
})();

// 2030 & 2050 scenario projection, monthly resolution over a 12-month
// underwriting horizon (Monte Carlo output surface, per the deck).
function clampScore(value: number): number {
  return Math.max(0, Math.min(100, value));
}

export const SCENARIO_DATA: ScenarioPoint[] = Array.from({ length: 13 }, (_, month) => {
  const t = month / 12;
  const baseline = 63 + 14 * t;
  const drySeasonStress = 64 + 30 * t + 4 * Math.sin(t * Math.PI * 0.6);
  const floodShock = 65 + 13 * t + 4 * Math.sin(t * Math.PI * 1.3);
  const mitigation = 63 - 15 * t;
  return {
    month,
    baseline: Math.round(clampScore(baseline) * 10) / 10,
    drySeasonStress: Math.round(clampScore(drySeasonStress) * 10) / 10,
    floodShock: Math.round(clampScore(floodShock) * 10) / 10,
    mitigation: Math.round(clampScore(mitigation) * 10) / 10,
  };
});

export const ACTIVITY_FEED: ActivityItem[] = [
  {
    id: "activity-sso",
    type: "login",
    title: "Aysel Karimova",
    subtitle: "Agricultural Credit Risk Officer",
    description:
      "Simulated internal-portal SSO session for Aysel with license, alerts, and pending climate reviews loaded.",
    timestamp: "2026-04-01T05:30:00+03:00",
    tags: [
      { label: "SSO Authenticated", value: "Internal portal SSO" },
      { label: "License tier", value: "Institutional Risk Pro" },
      { label: "Active portfolio risk", value: "47.9 / 100" },
      { label: "Overnight alerts", value: "1" },
      { label: "Pending reviews", value: "340 active loans" },
    ],
  },
  {
    id: "activity-loan-review",
    type: "loan-review",
    title: "Mustafa Demir",
    subtitle: "Karaman district — loan review workflow",
    description:
      "Karaman wheat loan case using crop-sensitive climate risk scoring, explainability, projections, and credit decision logging.",
    timestamp: "2026-04-01T09:00:00+03:00",
    tags: [
      { label: "Applicant", value: "Mustafa Demir" },
      { label: "Current risk", value: "64 / 100 — Medium" },
      { label: "Data sources", value: "Satellite · MGM · Soil · IPCC" },
      { label: "Status", value: "Application open" },
    ],
  },
];

export const REPORTS: ClimaReport[] = REGIONS.map((r) => ({
  id: `report-${r.id}`,
  regionId: r.id,
  title: "Agricultural Climate Risk Report",
  generatedAt: "2026-04-01",
  preparedFor: ORG_NAME,
}));

export function getRegion(id: string): Region | undefined {
  return REGIONS.find((r) => r.id === id);
}

export function getReport(id: string): ClimaReport | undefined {
  return REPORTS.find((r) => r.id === id);
}
