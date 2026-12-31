import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import type { Anomalies } from "@/shared/api";
import { Hint } from "@/shared/kit";
import { short } from "@/widgets/evaluation-report";

import { binsOf, placeOf } from "../model/scores";

const FILLS = { all: "bg-chart-1", some: "bg-chart-1", none: "bg-chart-2" };

/** How many rows have which score. What lies right of the line is marked. */
export function ScoreChart({ anomalies }: { anomalies: Anomalies }) {
  const bins = binsOf(anomalies);
  const most = Math.max(...anomalies.counts, 1);
  const { edges, limit } = anomalies;
  const at = `${placeOf(limit, edges) * 100}%`;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((part) => (edges[0] ?? 0) + part * ((edges.at(-1) ?? 1) - (edges[0] ?? 0)));
  return (
    <div className="space-y-1.5 text-xs">
      <div className="relative pt-5">
        <div
          className="flex h-44 items-end gap-0.5 border-b"
          role="group"
          aria-label={t`How many rows have which score`}
        >
          {bins.map((bin) => (
            <Hint
              key={bin.from}
              text={t`${plural(bin.count, { one: "# row", other: "# rows" })} with a score from ${short(bin.from)} to ${short(bin.to)}`}
            >
              <span className="flex h-full min-w-0 flex-1 items-end hover:bg-accent">
                <span
                  className={cn("w-full rounded-t-sm", FILLS[bin.marked])}
                  // A few odd rows beside thousands of usual ones would have no height at all.
                  style={{ height: bin.count ? `max(${(bin.count / most) * 100}%, 3px)` : 0 }}
                />
              </span>
            </Hint>
          ))}
        </div>
        <span
          className="pointer-events-none absolute inset-y-0 border-l-2 border-dashed border-foreground"
          style={{ left: at }}
        />
        <span className="absolute top-0 pl-2 font-bold" style={{ left: at }}>
          <Trans>marked</Trans>
        </span>
      </div>
      <div className="flex justify-between text-muted-foreground tabular-nums">
        {ticks.map((tick) => (
          <span key={tick}>{tick.toFixed(2)}</span>
        ))}
      </div>
    </div>
  );
}
