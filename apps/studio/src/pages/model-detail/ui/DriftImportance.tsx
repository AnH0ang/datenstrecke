import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CartesianGrid, ReferenceLine, Scatter, ScatterChart, XAxis, YAxis } from "recharts";

import { figure, percent } from "@/shared/lib/format";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@datenstrecke/ui/components/chart";
import { Plot } from "@/widgets/evaluation-report";

import { type DriftColumn, reachOf, stateOf } from "../model/drift";

const FILLS = { failed: "var(--destructive)", warned: "var(--warning)", passed: "var(--success)" };
const TICKS = [0, 1, 2, 5, 10, 20, 50, 100, 1000];
const MOST_NAMES = 5;

type Point = {
  name: string;
  importance: number;
  reach: number;
  status: DriftColumn["status"];
  judged: boolean;
  side: "start" | "end" | null;
};
type DotProps = { cx?: number; cy?: number; payload?: Point };

function Dot({ cx = 0, cy = 0, payload }: DotProps) {
  if (!payload) return null;
  const { name, status, judged, side } = payload;
  return (
    <g>
      <circle
        cx={cx}
        cy={cy}
        r={6}
        fill={judged ? FILLS[status] : "var(--muted-foreground)"}
        stroke="var(--foreground)"
        strokeWidth={1.5}
      />
      {side && (
        <text
          x={side === "start" ? cx + 11 : cx - 11}
          y={cy + 4}
          textAnchor={side}
          className="fill-foreground font-mono text-[0.6875rem]"
        >
          {name}
        </text>
      )}
    </g>
  );
}

/** Which drift matters: a column far to the right and far up moved, and the model depends on it. */
export function DriftImportance({ columns }: { columns: DriftColumn[] }) {
  const known = columns.filter((column) => column.importance !== null);
  if (known.length < 2) return null;
  const heaviest = Math.max(...known.map(({ importance }) => importance ?? 0));
  // The names of all columns would lie over each other where nothing happened.
  const named = new Set(
    known
      .filter(({ status, importance }) => status !== "passed" || importance === heaviest)
      .slice(0, MOST_NAMES)
      .map(({ name }) => name),
  );
  const points: Point[] = known.map((column) => {
    const importance = column.importance ?? 0;
    return {
      name: column.name,
      importance,
      reach: reachOf(column),
      status: column.status,
      judged: column.judged,
      side: named.has(column.name) ? (importance > heaviest * 0.75 ? "end" : "start") : null,
    };
  });
  const top = Math.max(...points.map(({ reach }) => reach), 2) * 1.15;
  return (
    <Plot
      title={t`Drift and importance`}
      hint={t`How many times its bound a column has reached. What lies above the line has drifted, and the further right, the more the model depends on it`}
    >
      <ChartContainer config={{} satisfies ChartConfig} className="aspect-auto h-64 w-full">
        <ScatterChart margin={{ left: 0, right: 16, top: 8, bottom: 16 }}>
          <CartesianGrid />
          <XAxis
            type="number"
            dataKey="importance"
            domain={[0, "auto"]}
            tickFormatter={(value: number) => percent(value)}
            label={{ value: t`Importance`, position: "insideBottom", offset: -8, fontSize: 11 }}
          />
          {/* A column that is far beyond its bound would press all others onto the axis. */}
          <YAxis
            type="number"
            dataKey="reach"
            scale="sqrt"
            domain={[0, top]}
            ticks={TICKS.filter((tick) => tick <= top)}
            tickFormatter={(value: number) => `${value}×`}
            width={44}
          />
          <ReferenceLine y={1} stroke="var(--destructive-ink)" strokeDasharray="4 4" strokeWidth={1.5} />
          <ChartTooltip
            cursor={false}
            content={({ payload }) => {
              const point = payload[0]?.payload as Point | undefined;
              return point ? (
                <div className="rounded-lg border bg-secondary-background px-2.5 py-1.5 text-xs shadow-xs">
                  <div className="font-mono font-medium">{point.name}</div>
                  <div>
                    <Trans>
                      {stateOf(point).title}, {figure(point.reach)} times the bound
                    </Trans>
                  </div>
                  <div className="text-muted-foreground">
                    <Trans>{percent(point.importance, 1)} of what the model uses</Trans>
                  </div>
                </div>
              ) : null;
            }}
          />
          <Scatter data={points} shape={<Dot />} isAnimationActive={false} />
        </ScatterChart>
      </ChartContainer>
    </Plot>
  );
}
