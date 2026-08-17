"use client";

import { Search, Bell, Printer, Globe } from "lucide-react";
import { useState } from "react";

export function Topbar({ title }: { title?: string }) {
  const [lang, setLang] = useState<"EN" | "TR">("EN");

  return (
    <header className="no-print flex h-16 shrink-0 items-center gap-4 border-b border-black/[0.08] bg-surface px-6">
      <div className="flex flex-1 items-center gap-3">
        {title ? <h1 className="text-base font-semibold text-ink">{title}</h1> : null}
        <div className="relative ml-auto max-w-sm flex-1">
          <Search
            size={15}
            className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-muted"
          />
          <input
            type="text"
            placeholder="Search farms, districts, or portfolios"
            className="w-full rounded-lg border border-black/[0.08] bg-page py-2 pr-3 pl-9 text-sm text-ink placeholder:text-ink-muted focus:border-brand-500 focus:ring-1 focus:ring-brand-500 focus:outline-none"
          />
        </div>
      </div>

      <button
        type="button"
        onClick={() => setLang((l) => (l === "EN" ? "TR" : "EN"))}
        className="flex items-center gap-1.5 rounded-lg border border-black/[0.08] px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-black/[0.03]"
        aria-label="Toggle language"
      >
        <Globe size={14} />
        {lang === "EN" ? "EN — English" : "TR — Türkçe"}
      </button>

      <button
        type="button"
        onClick={() => window.print()}
        className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-secondary hover:bg-black/[0.03]"
        aria-label="Print"
      >
        <Printer size={16} />
      </button>

      <button
        type="button"
        className="relative flex h-8 w-8 items-center justify-center rounded-lg text-ink-secondary hover:bg-black/[0.03]"
        aria-label="Notifications"
      >
        <Bell size={16} />
        <span className="absolute top-1 right-1.5 h-1.5 w-1.5 rounded-full bg-[#d03b3b]" />
      </button>

      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white">
        AK
      </div>
    </header>
  );
}
