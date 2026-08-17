"use client";

import dynamic from "next/dynamic";

// Leaflet touches `window` at import time, so the map must be loaded client-only.
export const RiskMap = dynamic(() => import("./RiskMap").then((m) => m.RiskMap), {
  ssr: false,
  loading: () => (
    <div className="flex h-[420px] w-full animate-pulse items-center justify-center rounded-lg bg-black/[0.03] text-xs text-ink-muted">
      Loading map…
    </div>
  ),
});
