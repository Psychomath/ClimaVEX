"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, Map, Briefcase, FileText, Cpu, Coins } from "lucide-react";
import { ClimaVexLogo } from "@/components/ui/ClimaVexLogo";
import { cn } from "@/lib/cn";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/regions", label: "Regions", icon: Map },
  { href: "/portfolio", label: "Portfolio", icon: Briefcase },
  { href: "/financial", label: "Financial", icon: Coins },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/model", label: "Model", icon: Cpu },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="no-print flex h-full w-56 shrink-0 flex-col border-r border-black/[0.08] bg-surface">
      <div className="flex h-16 items-center border-b border-black/[0.08] px-5">
        <ClimaVexLogo />
      </div>
      <nav className="flex flex-1 flex-col gap-1 p-3">
        {NAV_ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-brand-50 text-brand-700"
                  : "text-ink-secondary hover:bg-black/[0.03] hover:text-ink",
              )}
            >
              <Icon size={17} strokeWidth={2} />
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-black/[0.08] p-4 text-xs text-ink-muted">
        <p className="font-medium text-ink-secondary">Shahdeniz BHOS</p>
        <p>TEKNOFEST 2026 · Fintech</p>
      </div>
    </aside>
  );
}
