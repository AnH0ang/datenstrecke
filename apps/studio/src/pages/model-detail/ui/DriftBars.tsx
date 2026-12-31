import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { percent } from "@/shared/lib/format";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";
import { short } from "@/widgets/evaluation-report";

import type { DriftColumn } from "../model/drift";

type Props = {
  bars: DriftColumn["bars"];
  kind: DriftColumn["kind"];
  /** What the rows on each side are called. */
  names: { before: string; after: string };
  className?: string;
};

const FILLS = { before: "var(--muted-foreground)", after: "var(--chart-2)" };

/** The values of a column on both sides, as the share of the rows beside each other. */
export function DriftBars({ bars, kind, names, className = "h-56" }: Props) {
  const config = {
    before: { label: names.before, color: FILLS.before },
    after: { label: names.after, color: FILLS.after },
  } satisfies ChartConfig;
  return (
    <div className="space-y-2">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {(["before", "after"] as const).map((side) => (
          <li key={side} className="flex items-center gap-1.5">
            <span
              className="size-3 rounded-xs border"
              style={{ background: FILLS[side], opacity: side === "before" ? 0.55 : 1 }}
              aria-hidden
            />
            {names[side]}
          </li>
        ))}
      </ul>
      <ChartContainer config={config} className={`aspect-auto w-full ${className}`}>
        <BarChart data={bars} margin={{ left: 0, right: 4, top: 8, bottom: 0 }} barGap={1} barCategoryGap="18%">
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="label"
            minTickGap={10}
            interval={kind === "category" ? 0 : "preserveStartEnd"}
            tickFormatter={(value: string) => (value.length > 11 ? `${value.slice(0, 10)}…` : value)}
          />
          <YAxis tickFormatter={(value: number) => `${short(value * 100)}%`} width={44} />
          <ChartTooltip
            content={
              <ChartTooltipContent
                labelFormatter={(_, items) => (items[0]?.payload as DriftColumn["bars"][number] | undefined)?.title}
                formatter={(value, name) => (
                  <>
                    <span
                      className="size-2.5 shrink-0 rounded-[2px]"
                      style={{ background: FILLS[name as keyof typeof FILLS] }}
                    />
                    <span className="text-muted-foreground">{names[name as keyof typeof names]}</span>
                    <span className="ml-auto pl-3 font-mono font-medium tabular-nums">{percent(Number(value), 1)}</span>
                  </>
                )}
              />
            }
          />
          <Bar
            dataKey="before"
            fill={FILLS.before}
            fillOpacity={0.55}
            radius={[3, 3, 0, 0]}
            maxBarSize={36}
            isAnimationActive={false}
          />
          <Bar dataKey="after" fill={FILLS.after} radius={[3, 3, 0, 0]} maxBarSize={36} isAnimationActive={false} />
        </BarChart>
      </ChartContainer>
    </div>
  );
}
