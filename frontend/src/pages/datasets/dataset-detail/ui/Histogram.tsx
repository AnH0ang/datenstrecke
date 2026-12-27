import { cn } from "cn";

import type { Column } from "@/shared/api";
import { Hint } from "@/shared/kit";
import { count } from "@/shared/lib/format";

/** The distribution of a column, from the statistics of the whole snapshot. */
export function Histogram({ column, total, className }: { column: Column; total: number; className?: string }) {
  const highest = Math.max(...column.histogram.map((bin) => bin.count), 1);
  if (!column.histogram.length)
    return (
      <span className="text-xs text-muted-foreground">{column.distinct === total && total > 0 ? "unique" : ""}</span>
    );
  return (
    <div
      className={cn("flex h-7 w-36 items-end gap-px", className)}
      role="img"
      aria-label={`Distribution of ${column.name}`}
    >
      {column.histogram.map((bin) => (
        <Hint key={bin.label} text={`${bin.label}: ${count(bin.count)}`}>
          <span className="flex h-full flex-1 items-end hover:bg-accent">
            <span
              className="w-full rounded-t-[1px] bg-chart-2"
              style={{ height: bin.count ? `max(${(bin.count / highest) * 100}%, 1px)` : 0 }}
            />
          </span>
        </Hint>
      ))}
    </div>
  );
}
