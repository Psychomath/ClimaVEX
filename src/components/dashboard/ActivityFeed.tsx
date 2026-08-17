import { KeyRound, ClipboardList } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { ACTIVITY_FEED, ORG_NAME } from "@/lib/demo-content";
import { formatDateTime } from "@/lib/format";
import type { ActivityItem } from "@/lib/types";

const ICON: Record<ActivityItem["type"], typeof KeyRound> = {
  login: KeyRound,
  "loan-review": ClipboardList,
  alert: KeyRound,
  report: ClipboardList,
};

export function ActivityFeed() {
  return (
    <Card className="flex flex-col gap-4">
      <h3 className="text-sm font-semibold text-ink">Normal operations</h3>
      {ACTIVITY_FEED.map((item) => {
        const Icon = ICON[item.type];
        return (
          <div key={item.id} className="rounded-lg border border-black/[0.06] p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-50 text-brand-700">
                <Icon size={14} />
              </span>
              <div>
                <p className="text-sm font-medium text-ink">{item.title}</p>
                <p className="text-xs text-ink-muted">{item.subtitle}</p>
              </div>
              <span className="ml-auto text-[11px] text-ink-muted">{formatDateTime(item.timestamp)}</span>
            </div>
            <p className="text-xs text-ink-secondary">{item.description}</p>
            <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5">
              {item.tags.map((tag) => (
                <div key={tag.label} className="flex flex-col">
                  <dt className="text-[10px] text-ink-muted uppercase">{tag.label}</dt>
                  <dd className="text-xs font-medium text-ink">{tag.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        );
      })}
      <p className="text-[11px] text-ink-muted">{ORG_NAME}</p>
    </Card>
  );
}
