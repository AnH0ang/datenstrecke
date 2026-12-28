import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, XAxis, YAxis } from "recharts";

import { figure } from "@/shared/lib/format";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@/shared/ui/chart";

import { type ForecastPoint, timeShow } from "../model/forecast";
import { LINES, percent, short } from "../model/report";

const [ACTUAL, FORECAST, PLANNED] = LINES as [(typeof LINES)[0], (typeof LINES)[0], (typeof LINES)[0]];
const CONFIG = {
  actual: { label: "Actual", color: ACTUAL.color },
  predicted: { label: "Forecast", color: FORECAST.color },
  range: { label: "Range", color: FORECAST.color },
  planned: { label: "With your plans", color: PLANNED.color },
} satisfies ChartConfig;

type Props = {
  points: ForecastPoint[];
  /** The place at which the future begins. */
  ahead: number;
  every: string;
  /** The first times of the backtests, each of which was forecast from what was known before it. */
  starts?: string[];
  /** The share of the cases that the range holds, as far as it is known. */
  level?: number | undefined;
};

const Sample = ({ color, dash }: { color: string; dash: string }) => (
  <svg width="26" height="8" aria-hidden>
    <line x1="1" x2="25" y1="4" y2="4" stroke={color} strokeWidth="3" strokeDasharray={dash} />
  </svg>
);

/** What came, what was forecast for it, and what comes next with its range. */
export function ForecastChart({ points, ahead, every, starts = [], level }: Props) {
  const planned = points.some((point) => point.planned !== null);
  const ranged = points.some((point) => point.range !== null);
  const now = points[ahead]?.time;
  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <li className="flex items-center gap-1.5">
          <Sample {...ACTUAL} /> Actual
        </li>
        <li className="flex items-center gap-1.5">
          <Sample {...FORECAST} /> Forecast
        </li>
        {ranged && (
          <li className="flex items-center gap-1.5">
            <span className="size-3 border bg-chart-1/25" aria-hidden />
            {level === undefined ? "Range" : `Holds ${percent(level)} of the cases`}
          </li>
        )}
        {planned && (
          <li className="flex items-center gap-1.5">
            <Sample {...PLANNED} /> With your plans
          </li>
        )}
      </ul>
      <ChartContainer config={CONFIG} className="aspect-auto h-80 w-full">
        <ComposedChart data={points} margin={{ left: 0, right: 8, top: 20, bottom: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="time" minTickGap={32} tickFormatter={(time: string) => timeShow(time, every)} />
          <YAxis domain={["auto", "auto"]} tickFormatter={short} width={48} />
          {starts.map((start) => (
            <ReferenceLine key={start} x={start} stroke="var(--muted-foreground)" strokeDasharray="2 4" />
          ))}
          {now && (
            <ReferenceLine
              x={now}
              stroke="var(--foreground)"
              strokeWidth={2}
              label={{ value: "from here on", position: "top", fontSize: 11, fill: "var(--foreground)" }}
            />
          )}
          <ChartTooltip
            content={
              <ChartTooltipContent
                labelFormatter={(_, items) => timeShow(String(items[0]?.payload.time ?? ""), every, true)}
                formatter={(value, name) => (
                  <>
                    <span className="text-muted-foreground">{CONFIG[name as keyof typeof CONFIG]?.label ?? name}</span>
                    <span className="ml-auto pl-4 font-mono font-medium tabular-nums">
                      {Array.isArray(value)
                        ? value.map((end) => figure(Number(end))).join(" to ")
                        : figure(Number(value))}
                    </span>
                  </>
                )}
              />
            }
          />
          {ranged && (
            <Area
              dataKey="range"
              stroke="none"
              fill="var(--color-range)"
              fillOpacity={0.25}
              activeDot={false}
              isAnimationActive={false}
            />
          )}
          <Line
            dataKey="actual"
            stroke="var(--color-actual)"
            strokeWidth={3}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="predicted"
            stroke="var(--color-predicted)"
            strokeWidth={3}
            strokeDasharray={FORECAST.dash}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          {planned && (
            <Line
              dataKey="planned"
              stroke="var(--color-planned)"
              strokeWidth={3}
              strokeDasharray={PLANNED.dash}
              dot={false}
              connectNulls={false}
              isAnimationActive={false}
            />
          )}
        </ComposedChart>
      </ChartContainer>
    </div>
  );
}
