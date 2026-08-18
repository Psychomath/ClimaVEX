import { readFile } from "node:fs/promises";
import path from "node:path";
import type {
  EventValidation,
  FinanceReport,
  MonteCarloReport,
  RegionForecast,
  ScenarioProjections,
  TrainingRun,
} from "./types";

const ARTIFACTS_DIR = path.join(process.cwd(), "ml-service", "artifacts");

/** The FastAPI service in ml-service/. Only the live forecast needs it —
 * training metrics are read straight off disk, so the /model page still
 * renders with the service down. */
const ML_SERVICE_URL = process.env.ML_SERVICE_URL ?? "http://127.0.0.1:8001";

async function readArtifact<T>(fileName: string): Promise<T | null> {
  try {
    return JSON.parse(await readFile(path.join(ARTIFACTS_DIR, fileName), "utf-8")) as T;
  } catch {
    return null;
  }
}

/** The XGBoost drought-forecast run (ml-service/train_xgb.py). */
export async function getXgboostRun(): Promise<TrainingRun | null> {
  return readArtifact<TrainingRun>("xgb-training-run.json");
}

/** The LSTM run on the identical task and splits (ml-service/train_lstm.py). */
export async function getLstmRun(): Promise<TrainingRun | null> {
  return readArtifact<TrainingRun>("lstm-training-run.json");
}

/** Backtest against documented real climate events (ml-service/validate_events.py). */
export async function getEventValidation(): Promise<EventValidation | null> {
  return readArtifact<EventValidation>("event-validation.json");
}

/** Phase 5: per-region default probability, premium and subsidy
 * (ml-service/finance_report.py). */
export async function getFinanceReport(): Promise<FinanceReport | null> {
  return readArtifact<FinanceReport>("finance-report.json");
}

/** Phase 5: Monte Carlo portfolio loss distribution (ml-service/simulate.py). */
export async function getMonteCarloReport(): Promise<MonteCarloReport | null> {
  return readArtifact<MonteCarloReport>("monte-carlo.json");
}

/** Phase 5: CMIP6-projected monthly risk profiles (ml-service/scenarios.py). */
export async function getScenarioProjections(): Promise<ScenarioProjections | null> {
  return readArtifact<ScenarioProjections>("scenario-projections.json");
}

/** Live one-month-ahead forecast for a region.
 *
 * Returns null rather than throwing when the ML service is unreachable: the
 * forecast is supplementary to a region page whose risk scores come from the
 * database, so a service that is down should cost the reader one card, not the
 * whole page. */
export async function getRegionForecast(regionId: string): Promise<RegionForecast | null> {
  try {
    const response = await fetch(`${ML_SERVICE_URL}/forecast/${encodeURIComponent(regionId)}`, {
      signal: AbortSignal.timeout(4000),
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as RegionForecast;
  } catch {
    return null;
  }
}
