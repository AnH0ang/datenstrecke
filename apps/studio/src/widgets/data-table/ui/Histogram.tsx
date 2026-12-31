import { t } from "@lingui/core/macro";
import { cn } from "cn";

import type { Column } from "@/shared/api";
import { Hint } from "@/shared/kit";
import { count } from "@/shared/lib/format";

type Props = {
  column: Pick<Column, "name" | "distinct" | "histogram">;
  total: number;
  className?: string;
  /** Leaves the tooltips to the browser, for a table with hundreds of bins. */
  plain?: boolean;
};

/** The distribution of a column. */
export function Histogram({ column, total, className, plain }: Props) {
  const highest = Math.max(...column.histogram.map((bin) => bin.count), 1);
  if (!column.histogram.length)
    return (
      <span className="text-xs text-muted-foreground">{column.distinct === total && total > 0 ? t`unique` : ""}</span>
    );
  return (
    <div
      className={cn("flex h-7 w-36 items-end gap-px", className)}
      role="img"
      aria-label={t`Distribution of ${column.name}`}
    >
      {column.histogram.map((bin, index) => {
        const text = `${bin.label}: ${count(bin.count)}`;
        const bar = (
          <span
            key={index}
            className="flex h-full flex-1 items-end hover:bg-accent"
            {...(plain ? { title: text } : {})}
          >
            <span
              className="w-full rounded-t-[1px] bg-chart-2"
              style={{ height: bin.count ? `max(${(bin.count / highest) * 100}%, 1px)` : 0 }}
            />
          </span>
        );
        return plain ? (
          bar
        ) : (
          <Hint key={index} text={text}>
            {bar}
          </Hint>
        );
      })}
    </div>
  );
}
