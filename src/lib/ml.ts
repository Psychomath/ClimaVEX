import { readFile } from "node:fs/promises";
import path from "node:path";
import type { TrainingRun } from "./types";

const METRICS_PATH = path.join(process.cwd(), "ml-service", "artifacts", "latest-training-run.json");

/** Reads the most recent training run written by ml-service/train.py, if any. */
export async function getLatestTrainingRun(): Promise<TrainingRun | null> {
  try {
    const raw = await readFile(METRICS_PATH, "utf-8");
    return JSON.parse(raw) as TrainingRun;
  } catch {
    return null;
  }
}
