import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMemo } from "react";

import { type Effect, type Report, short } from "../model/report";
import { Plot } from "./Plot";

const [ROW, BINS] = [34, 110];

/** Dots at the same place are stacked around the line, and closer to each other where there are many. */
function swarm({ points }: Effect, place: (value: number) => number) {
  const bins = points.map(([value]) => Math.round((place(value) / 100) * BINS));
  const crowds = new Map<number, number>();
  for (const bin of bins) crowds.set(bin, (crowds.get(bin) ?? 0) + 1);
  const gap = Math.min(3, (ROW - 8) / Math.max(...crowds.values()));
  const before = new Map<number, number>();
  return points.map(([value, rank], index) => {
    const bin = bins[index] ?? 0;
    const at = before.get(bin) ?? 0;
    before.set(bin, at + 1);
    // 0, 1, -1, 2, -2 … steps away from the middle.
    const step = at % 2 ? (at + 1) / 2 : -at / 2;
    return { x: place(value), y: ROW / 2 + step * gap, rank };
  });
}

/** The Shapley values of single rows: where the model is pushed, and by low or by high values. */
export function Effects({ report }: { report: Report }) {
  const shown = useMemo(() => report.effects.slice(0, 12), [report]);
  const most = Math.max(...shown.flatMap((item) => item.points.map(([value]) => Math.abs(value))), 1e-9);
  /** In percent of the width, with room for a dot at both ends. */
  const place = (value: number) => 1 + ((value / most + 1) / 2) * 98;
  const outcome = report.outcomes[0] ?? "";
  const single = shown.some((item) => item.points.length > 0);
  return (
    <Plot
      title={t`Effects on single predictions`}
      hint={
        single ? (
          <>
            {outcome ? (
              <Trans>
                Each dot is a row. Right of the line, its value makes{" "}
                <span className="font-mono text-[0.93em]">{outcome}</span> more likely.
              </Trans>
            ) : (
              <Trans>Each dot is a row. Right of the line, its value makes the prediction higher.</Trans>
            )}{" "}
            <Trans>Shapley values of {shown[0]?.points.length ?? 0} rows</Trans>
          </>
        ) : (
          t`The average size of the Shapley values, over all classes`
        )
      }
    >
      <div className="space-y-1">
        {shown.map((item) => (
          <div key={item.feature} className="grid grid-cols-[8rem_minmax(0,1fr)_3.5rem] items-center gap-3">
            <span className="truncate text-right font-mono text-[0.6875rem]" title={item.feature}>
              {item.feature}
            </span>
            {single ? (
              <svg
                height={ROW}
                className="w-full"
                role="img"
                aria-label={t`${item.feature} moves a prediction by ${short(item.average)} on average`}
              >
                <line x1="0" x2="100%" y1={ROW / 2} y2={ROW / 2} stroke="var(--muted-foreground)" opacity="0.25" />
                <line x1="50%" x2="50%" y1="0" y2={ROW} stroke="var(--foreground)" strokeWidth="1.5" />
                {swarm(item, place).map((dot, index) => (
                  <circle
                    key={index}
                    cx={`${dot.x}%`}
                    cy={dot.y}
                    r="2.6"
                    fill={
                      dot.rank === null
                        ? "var(--muted-foreground)"
                        : `color-mix(in oklab, var(--chart-1) ${Math.round(dot.rank * 100)}%, var(--chart-2))`
                    }
                  />
                ))}
              </svg>
            ) : (
              <div
                className="h-4 rounded-sm border bg-chart-2"
                style={{ width: `${(item.average / (shown[0]?.average || 1)) * 100}%` }}
              />
            )}
            <span
              className="text-right text-xs text-muted-foreground tabular-nums"
              title={t`Average size of the effect`}
            >
              {short(item.average)}
            </span>
          </div>
        ))}
      </div>
      {single && (
        <div className="mt-4 flex flex-wrap items-center justify-end gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="flex items-center gap-2">
            <Trans>
              low value
              <span
                className="h-2.5 w-24 rounded-full border"
                style={{ background: "linear-gradient(to right in oklab, var(--chart-2), var(--chart-1))" }}
              />
              high value
            </Trans>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-full bg-muted-foreground" /> <Trans>text</Trans>
          </span>
        </div>
      )}
    </Plot>
  );
}
