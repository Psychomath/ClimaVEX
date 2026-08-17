export type RiskLevel = 1 | 2 | 3 | 4 | 5;

export type EntityType = "farm" | "district" | "portfolio";

export interface RiskSubScores {
  drought: number; // 0-100, higher = worse
  flood: number;
  soil: number;
  yield: number;
}

export interface ClimateIndicators {
  rainfallMm: number;
  temperatureC: number;
  soilMoisturePct: number;
  vegetationIndex: number; // NDVI, 0-1
  droughtIndex: number; // 0-100
  floodExposure: number; // 0-100
}

export interface Region {
  id: string;
  name: string;
  type: EntityType;
  crop: string;
  areaHa: number;
  country: string;
  district: string;
  lat: number;
  lng: number;
  riskScore: number; // 0-100
  riskLevel: RiskLevel;
  subScores: RiskSubScores;
  climate: ClimateIndicators;
  lastSnapshot: string; // ISO date
  farmerName?: string;
  loansCount: number;
  exposureTry: number;
  expectedClimateImpactTry: number;
  capitalBufferTry: number;
  interpretation: string;
  recommendedAction: string;
}

export interface ScenarioPoint {
  month: number;
  baseline: number;
  drySeasonStress: number;
  floodShock: number;
  mitigation: number;
}

export type AlertSeverity = "warning" | "critical";

export interface PortfolioAlert {
  id: string;
  severity: AlertSeverity;
  title: string;
  description: string;
  regionId: string;
  affectedLoans: number;
  clusterExposureTry: number;
  stressTestNote: string;
  defaultRiskIncreasePct: [number, number];
  timestamp: string;
}

export interface LoanCell {
  id: string;
  regionId: string;
  riskLevel: RiskLevel;
}

export interface PortfolioSummary {
  totalExposureTry: number;
  weightedRisk: number;
  regionsMonitored: number;
  highRiskRegions: number;
  totalLoans: number;
  orgName: string;
}

export type ActivityType = "login" | "loan-review" | "alert" | "report";

export interface ActivityItem {
  id: string;
  type: ActivityType;
  title: string;
  subtitle: string;
  description: string;
  timestamp: string;
  tags: { label: string; value: string }[];
}

export interface ClimaReport {
  id: string;
  regionId: string;
  title: string;
  generatedAt: string;
  preparedFor: string;
}

export interface TrainingRun {
  trainedAt: string;
  status: string;
  note: string;
  features: string[];
  numSamples: number;
  numTrainSamples: number;
  numValidationSamples: number;
  bestIteration: number;
  rounds: number[];
  trainLoss: number[];
  validationLoss: number[];
  trainAccuracy: number[];
  validationAccuracy: number[];
  finalValidationAccuracy: number;
  featureImportance: Record<string, number>;
  /** Only present on real-data runs — 5-fold cross-validation results, the
   * trustworthy accuracy estimate (a single train/val split is too small/
   * noisy to trust on its own with ~100 samples). See ml-service/train_real.py. */
  crossValidation?: {
    foldAccuracies: number[];
    meanAccuracy: number;
    stdAccuracy: number;
  };
  /** risk_level values (1-5) with zero examples in the training data, if any. */
  missingClasses?: number[];
}
