import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, XAxis, YAxis } from "recharts";

import { figure, moment } from "@/shared/lib/format";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";

import { axisOf, boundsText, expectedOf, type Judged, ticksOf, valueText } from "../model/checks";

const CONFIG = {
  value: { label: t`Value`, color: "var(--chart-2)" },
  expected: { label: t`Expected`, color: "var(--success)" },
  min: { label: t`Fails below`, color: "var(--destructive-ink)" },
  max: { label: t`Fails above`, color: "var(--destructive-ink)" },
} satisfies ChartConfig;

type Point = Judged & { at: string; min: number | null; max: number | null };
type DotProps = { cx?: number; cy?: number; index?: number; payload?: Point; size?: number };

/** Only a result that was not as expected has a mark, so that it is seen at once. */
function Mark({ cx, cy, payload, size = 5 }: DotProps) {
  if (payload?.status !== "failed" || cx === undefined || cy === undefined) return null;
  const fill = payload.severity === "warn" ? "var(--warning)" : "var(--destructive)";
  return <circle cx={cx} cy={cy} r={size} fill={fill} stroke="var(--border)" strokeWidth={1.5} />;
}

/** The point under the pointer. A mark keeps its colour there. */
const Pointed = ({ cx, cy, payload }: DotProps) =>
  payload?.status === "failed" ? (
    <Mark cx={cx ?? 0} cy={cy ?? 0} payload={payload} size={7} />
  ) : (
    <circle cx={cx} cy={cy} r={4} fill="var(--color-value)" stroke="var(--border)" strokeWidth={1.5} />
  );

type Props = {
  results: Judged[];
  className?: string;
  /** With numbers and times beside the lines, for a chart that is large enough. */
  axes?: boolean;
  /** What began with a result, such as a new version. */
  marks?: { created_at: string; label: string }[];
};

/** The value of a check over time on the range that was expected at each time. */
export function CheckChart({ results, className, axes = false, marks = [] }: Props) {
  const known = results.filter((item) => item.value !== null);
  const [low, high] = axisOf(known);
  const points = known.map((item) => ({
    ...item,
    at: moment(item.created_at),
    min: item.bounds.min,
    max: item.bounds.max,
    expected: expectedOf(item.bounds, [low, high]),
  }));
  const last = known.at(-1);
  const text = last ? boundsText(last, [low, high]) : null;
  return (
    <>
      <ChartContainer config={CONFIG} className={cn("aspect-auto h-24 w-full", className)}>
        <ComposedChart data={points} margin={{ top: marks.length ? 22 : 6, right: 6, bottom: 6, left: axes ? 0 : 6 }}>
          {axes && <CartesianGrid vertical={false} />}
          <XAxis dataKey="created_at" hide={!axes} height={22} minTickGap={24} tickFormatter={moment} />
          <YAxis
            hide={!axes}
            domain={[low, high]}
            {...(axes ? { ticks: ticksOf([low, high]) } : {})}
            allowDataOverflow
            width={52}
            tickFormatter={(value) => figure(value)}
          />
          {marks.map(({ created_at, label }) => (
            <ReferenceLine
              key={created_at}
              x={created_at}
              stroke="var(--muted-foreground)"
              strokeWidth={1.5}
              label={{ value: label, position: "top", fontSize: 11, fill: "var(--foreground)" }}
            />
          ))}
          {/* Below the chart, or it would cover the point that it is about. */}
          <ChartTooltip
            position={{ y: 0 }}
            allowEscapeViewBox={{ x: false, y: true }}
            wrapperStyle={{ top: "100%", zIndex: 10 }}
            content={
              <ChartTooltipContent
                className="max-w-64"
                formatter={(_, name, { payload }) => (
                  <>
                    <span className="text-muted-foreground">{CONFIG[name as keyof typeof CONFIG]?.label ?? name}</span>
                    <span className="ml-auto font-mono font-medium tabular-nums">{valueText(payload as Point)}</span>
                  </>
                )}
                labelFormatter={(_, [item]) => {
                  const point = item?.payload as Point | undefined;
                  return (
                    <>
                      {point?.at}
                      {point?.detail && <span className="block font-normal text-muted-foreground">{point.detail}</span>}
                    </>
                  );
                }}
              />
            }
          />
          <Area
            dataKey="expected"
            type="step"
            stroke="none"
            fill="var(--color-expected)"
            fillOpacity={0.25}
            tooltipType="none"
            activeDot={false}
            isAnimationActive={false}
          />
          {(["min", "max"] as const).map((side) => (
            <Line
              key={side}
              dataKey={side}
              type="step"
              stroke={`var(--color-${side})`}
              strokeWidth={1.5}
              strokeDasharray="4 4"
              tooltipType="none"
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
          ))}
          <Line
            dataKey="value"
            stroke="var(--color-value)"
            strokeWidth={3}
            dot={<Mark />}
            activeDot={<Pointed />}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ChartContainer>
      {text && (
        <p className="flex flex-wrap gap-x-4 gap-y-1 pt-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <span className="size-3 border bg-success/25" /> <Trans>Expected {text.expected}</Trans>
          </span>
          {text.fails && (
            <span className="flex items-center gap-1.5">
              <span className="w-4 border-t-[1.5px] border-dashed border-destructive-ink" />{" "}
              <Trans>Fails {text.fails}</Trans>
            </span>
          )}
        </p>
      )}
    </>
  );
}
