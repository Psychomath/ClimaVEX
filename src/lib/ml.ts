import { readFile } from "node:fs/promises";
import path from "node:path";
import type { TrainingRun } from "./types";

const ARTIFACTS_DIR = path.join(process.cwd(), "ml-service", "artifacts");
const REAL_RUN_PATH = path.join(ARTIFACTS_DIR, "real-training-run.json");
const SYNTHETIC_RUN_PATH = path.join(ARTIFACTS_DIR, "latest-training-run.json");

async function readRun(filePath: string): Promise<TrainingRun | null> {
  try {
    const raw = await readFile(filePath, "utf-8");
    return JSON.parse(raw) as TrainingRun;
  } catch {
    return null;
  }
}

/** Reads the most recent training run. Prefers the real-data run
 * (ml-service/train_real.py) over the synthetic proof-of-concept
 * (ml-service/train.py) when both exist — the dashboard should show the
 * more meaningful one by default. Callers can branch on `run.status`
 * ("REAL_DATA" vs "SYNTHETIC_PLACEHOLDER") to render either differently. */
export async function getLatestTrainingRun(): Promise<TrainingRun | null> {
  return (await readRun(REAL_RUN_PATH)) ?? (await readRun(SYNTHETIC_RUN_PATH));
}
