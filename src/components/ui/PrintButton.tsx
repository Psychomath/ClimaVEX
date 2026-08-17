"use client";

import { Printer } from "lucide-react";

export function PrintButton() {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="no-print flex items-center gap-1.5 rounded-lg border border-black/[0.08] px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-black/[0.03]"
    >
      <Printer size={14} /> Print preview
    </button>
  );
}
