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

/** Monthly risk profile per CMIP6 scenario, from ml-service/scenarios.py.
 * Series keys are "baseline" and "<scenario>|<horizon>", e.g. "ssp5_8_5|2050". */
export interface ScenarioProjections {
  model: string;
  method: string;
  baselinePeriod: string;
  horizons: Record<string, string>;
  caveats: string[];
  /** series -> regionId -> month(1-12) -> risk score */
  series: Record<string, Record<string, Record<string, number>>>;
}

/** Per-region financial conversion of the climate index
 * (ml-service/finance_report.py). */
export interface FinanceReport {
  generatedAt: string;
  totals: {
    exposureTry: number;
    loans: number;
    weightedPd: number;
    expectedCreditLossTry: number;
    commercialPremiumTry: number;
    statePaysTry: number;
    farmerPaysTry: number;
    portfolioPremiumRate: number;
  };
  anchors: {
    baselineAgriculturalPd: number;
    baselinePdSource: string;
    sectorNplCrosscheck: number;
    sectorNplSource: string;
    subsidyRate: number;
    subsidySource: string;
  };
  assumptions: {
    lgd: number;
    climateBeta: number;
    lossSeverity: number;
    premiumLoading: number;
    credibilityConstantYears: number;
  };
  sensitivity: {
    beta: number;
    minPd: number;
    maxPd: number;
    pdSpreadRatio: number;
    totalExpectedLoss: number;
    worstRegionShareOfLoss: number;
  }[];
  regions: {
    regionId: string;
    name: string;
    exposureTry: number;
    loansCount: number;
    currentRiskScore: number;
    meanAnnualRisk: number;
    defaultProbability: number;
    expectedCreditLossTry: number;
    lossYearRate: number;
    purePremiumRate: number;
    commercialPremiumTry: number;
    statePaysTry: number;
    farmerPaysTry: number;
    subsidyFlatTry: number;
    subsidyRiskTargetedTry: number;
  }[];
  caveats: string[];
}

/** Monte Carlo portfolio loss distribution under each climate scenario
 * (ml-service/simulate.py). */
export interface MonteCarloReport {
  generatedAt: string;
  simulations: number;
  totalExposureTry: number;
  assumptions: {
    baselinePd: number;
    lgd: number;
    climateBeta: number;
    correlationShrinkage: number;
  };
  runs: {
    scenario: string;
    meanLoss: number;
    var95: number;
    var99: number;
    expectedShortfall99: number;
    meanPeakRisk: Record<string, number>;
  }[];
  independentComparison: {
    scenario: string;
    meanLoss: number;
    var95: number;
    var99: number;
    expectedShortfall99: number;
  };
  caveats: string[];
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

/** Skill of a forecast against the two baselines it has to beat. `r2VsPersistence`
 * is the meaningful one: soil moisture is autocorrelated, so beating only
 * climatology would prove nothing more than that fact. */
export interface ForecastSkill {
  mae: number;
  rmse: number;
  climatologyMae: number;
  persistenceMae: number;
  r2VsClimatology: number;
  r2VsPersistence: number;
  correlation: number;
}

/** A training run from ml-service (train_xgb.py or train_lstm.py). Both models
 * solve the identical task on identical splits so they are directly
 * comparable — see ml-service/dataset.py for why the task is a soil-moisture
 * forecast rather than a risk-level one. */
export interface TrainingRun {
  trainedAt: string;
  model: "xgboost" | "lstm";
  status: string;
  task: string;
  taskDescription: string;
  note: string;
  sequenceLength: number;
  horizonMonths: number;
  numSamples: number;
  numTrainSamples: number;
  numValidationSamples: number;
  numTestSamples: number;
  numRegions?: number;
  rounds: number[];
  trainLoss: number[];
  validationLoss: number[];
  test: ForecastSkill;
  /** XGBoost only. */
  features?: string[];
  bestIteration?: number;
  featureImportance?: Record<string, number>;
  shapTopFeatures?: { feature: string; meanAbsShap: number }[];
  shapByLag?: Record<string, number>;
  crossValidation?: {
    scheme: string;
    meanR2VsClimatology: number;
    meanR2VsPersistence: number;
    folds?: ForecastSkill[];
  };
  /** LSTM only. */
  architecture?: {
    type: string;
    hiddenSize: number;
    layers: number;
    headSize: number;
    dropout: number;
    parameters: number;
  };
  bestEpoch?: number;
  comparisonWithXgboost?: {
    xgboostR2VsPersistence: number;
    lstmR2VsPersistence: number;
    delta: number;
  };
}

/** Backtest of the risk index against documented real climate events
 * (ml-service/validate_events.py). */
export interface EventValidation {
  generatedAt: string;
  hitPercentileThreshold: number;
  chanceLevel: number;
  overallHitRate: number;
  totalHits: number;
  totalChecked: number;
  caveats: string[];
  events: {
    name: string;
    hazard: string;
    description: string;
    approximateLocation: boolean;
    hits: number;
    checked: number;
    hitRate: number;
  }[];
}

/** One month-ahead soil-moisture forecast for a region, with the SHAP
 * attributions behind it. Served by the ML service's /forecast endpoint. */
export interface RegionForecast {
  regionId: string;
  horizonMonths: number;
  targetYear: number;
  targetMonth: number;
  lastObservedYear: number;
  lastObservedMonth: number;
  currentSoilAnomaly: number;
  predictedSoilAnomaly: number;
  direction: "drying" | "wetting" | "stable";
  interpretation: string;
  topContributions: { feature: string; value: number; contribution: number }[];
  baseValue: number;
  modelSkill: {
    r2VsClimatology: number | null;
    r2VsPersistence: number | null;
    correlation: number | null;
    maeSigma: number | null;
  };
}
