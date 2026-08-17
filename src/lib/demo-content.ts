// Decorative demo content with no database model behind it yet — there's no
// auth/audit-log system in Phase 2, so the dashboard's "recent activity" feed
// (SSO session card, loan-review workflow card) stays static. Revisit if this
// moves past demo stage (see PLAN.md Phase 2 notes).

import type { ActivityItem } from "./types";

export const ORG_NAME = "Anatolian Agricultural Finance Group";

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
