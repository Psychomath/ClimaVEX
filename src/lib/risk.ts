import type { RiskLevel } from "./types";

export interface RiskLevelMeta {
  level: RiskLevel;
  label: string;
  labelTr: string;
  color: string;
  bg: string;
  ring: string;
}

// Fixed status/severity scale — never reused for categorical series.
// Levels 2-5 are the dataviz skill's reserved status steps (good/warning/serious/critical);
// level 1 borrows the palette's "success text" green for a fifth, best-case tier.
export const RISK_LEVELS: Record<RiskLevel, RiskLevelMeta> = {
  1: {
    level: 1,
    label: "Very Low",
    labelTr: "Çok Düşük",
    color: "#006300",
    bg: "#e4f3e4",
    ring: "#b8ddb8",
  },
  2: {
    level: 2,
    label: "Low",
    labelTr: "Düşük",
    color: "#0ca30c",
    bg: "#e4f6e2",
    ring: "#bce8ba",
  },
  3: {
    level: 3,
    label: "Medium",
    labelTr: "Orta",
    color: "#a56a06",
    bg: "#fdf1d8",
    ring: "#f6d894",
  },
  4: {
    level: 4,
    label: "High",
    labelTr: "Yüksek",
    color: "#b8461f",
    bg: "#fbe6dc",
    ring: "#f2b89c",
  },
  5: {
    level: 5,
    label: "Very High",
    labelTr: "Çok Yüksek",
    color: "#d03b3b",
    bg: "#fbe2e2",
    ring: "#f0aaaa",
  },
};

// Solid marker/fill colors (used on the map + heatmap cells, not text-on-light contexts)
export const RISK_FILL: Record<RiskLevel, string> = {
  1: "#006300",
  2: "#0ca30c",
  3: "#fab219",
  4: "#ec835a",
  5: "#d03b3b",
};

export function riskLevelFromScore(score: number): RiskLevel {
  if (score <= 15) return 1;
  if (score <= 35) return 2;
  if (score <= 70) return 3;
  if (score <= 90) return 4;
  return 5;
}

export function riskMeta(level: RiskLevel): RiskLevelMeta {
  return RISK_LEVELS[level];
}

export function riskMetaFromScore(score: number): RiskLevelMeta {
  return RISK_LEVELS[riskLevelFromScore(score)];
}
