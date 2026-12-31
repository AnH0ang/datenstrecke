import { CartesianGrid, Line, LineChart, ReferenceLine, XAxis, YAxis } from "recharts";

import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";

import { overlay } from "../model/overlay";
import { LINES, type Point, short } from "../model/report";

export type Mark = { x: number; label: string };

type Props = {
  /** By the name that the legend shows. A single line needs no legend. */
  curves: Record<string, Point[]>;
  x: string;
  y: string;
  /** Both axes go from 0 to 1, or only the one across. */
  unit?: boolean | "across" | undefined;
  diagonal?: boolean | undefined;
  /** A level that says nothing, such as a lift of 1. */
  level?: number | undefined;
  mark?: Mark | undefined;
  /** Marks the points of a single curve. Several are drawn between their points. */
  dots?: boolean | undefined;
};

/** Which line is which, by colour and by pattern. */
export const Legend = ({ names }: { names: string[] }) => (
  <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
    {names.map((name, index) => (
      <li key={name} className="flex items-center gap-1.5">
        <svg width="26" height="8" aria-hidden>
          <line
            x1="1"
            x2="25"
            y1="4"
            y2="4"
            stroke={LINES[index]?.color}
            strokeWidth="3"
            strokeDasharray={LINES[index]?.dash}
          />
        </svg>
        <span className="font-mono">{name}</span>
      </li>
    ))}
  </ul>
);

/** One or a few curves over each other. */
export function Lines({ curves, x, y, unit, diagonal, level, mark, dots }: Props) {
  const names = Object.keys(curves);
  const config = Object.fromEntries(
    names.map((name, index) => [`y${index}`, { label: names.length > 1 ? name : y, color: LINES[index]?.color ?? "" }]),
  ) satisfies ChartConfig;
  const domain = unit === true ? [0, 1] : ["auto", "auto"];
  return (
    <div className="space-y-3">
      {names.length > 1 && <Legend names={names} />}
      <ChartContainer config={config} className="aspect-auto h-64 w-full">
        <LineChart data={overlay(Object.values(curves))} margin={{ left: 0, right: 8, top: 8, bottom: 16 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="x"
            type="number"
            domain={unit ? [0, 1] : ["dataMin", "dataMax"]}
            tickFormatter={short}
            tickCount={6}
            label={{ value: x, position: "insideBottom", offset: -8, fontSize: 11 }}
          />
          <YAxis domain={domain} tickFormatter={short} width={48} tickCount={6} />
          {diagonal && (
            <ReferenceLine
              segment={[
                { x: 0, y: 0 },
                { x: 1, y: 1 },
              ]}
              stroke="var(--muted-foreground)"
              strokeDasharray="4 4"
            />
          )}
          {level !== undefined && <ReferenceLine y={level} stroke="var(--muted-foreground)" strokeDasharray="4 4" />}
          {mark && (
            <ReferenceLine
              x={mark.x}
              stroke="var(--foreground)"
              strokeWidth={2}
              label={{ value: mark.label, position: "insideTopRight", fontSize: 11, fill: "var(--foreground)" }}
            />
          )}
          <ChartTooltip
            content={
              <ChartTooltipContent labelFormatter={(_, items) => `${x} ${short(Number(items[0]?.payload.x ?? 0))}`} />
            }
          />
          {names.map((name, index) => (
            <Line
              key={name}
              dataKey={`y${index}`}
              stroke={LINES[index]?.color ?? ""}
              strokeWidth={3}
              strokeDasharray={names.length > 1 ? (LINES[index]?.dash ?? "") : ""}
              dot={Boolean(dots) && names.length === 1}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ChartContainer>
    </div>
  );
}
