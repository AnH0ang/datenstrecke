import { useMemo } from "react";
import {
  Bar,
  BarChart,
  type BarShapeProps,
  CartesianGrid,
  Line,
  LineChart,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartCreateOutput } from "@/shared/api";
import { count, figure } from "@/shared/lib/format";
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/shared/ui/chart";

import { barsOf, type Box, boxesOf, dotsOf, isAdded, placeLabel } from "../model/shape";
import { type ChartSpec, MEASURES } from "../model/spec";

/** The first one is what the other charts of the Studio are drawn in. */
const COLORS = ["var(--chart-2)", "var(--chart-1)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];
const colorOf = (name: string, index: number) =>
  name === "Other" ? "var(--muted-foreground)" : (COLORS[index] ?? "var(--muted-foreground)");
const AXIS = { tickLine: false, axisLine: false } as const;
const tick = (value: number | string) => (typeof value === "number" ? figure(value) : value);
const LINE = 28;

/** A chart whose rows are the places. It grows with them, and long names stay readable. */
const tall = (places: number, lines = 1) => ({ height: Math.max(places * Math.max(LINE, lines * 14 + 8), 80) + 56 });

export function ChartPlot({ spec, answer }: { spec: ChartSpec; answer: ChartCreateOutput }) {
  const names = answer.series;
  const colored = names.length > 1 || names[0] !== "";
  const config = useMemo<ChartConfig>(() => {
    const measured = spec.kind === "histogram" ? MEASURES.count : MEASURES[spec.measure ?? "count"];
    return Object.fromEntries(
      names.map((name, index) => [`s${index}`, { label: colored ? name : measured, color: colorOf(name, index) }]),
    );
  }, [names, colored, spec.kind, spec.measure]);
  // Above the plot, where it is clear of the name of the axis. `value` holds the key of the series in every chart.
  const legend = colored && <ChartLegend verticalAlign="top" content={<ChartLegendContent nameKey="value" />} />;
  if (spec.kind === "box") return <Boxes spec={spec} boxes={boxesOf(answer)} />;
  if (spec.kind === "scatter") {
    const time = answer.axis === "time";
    const label = (value: number) =>
      time ? placeLabel(new Date(value).toISOString(), { ...answer, every: "day" }) : figure(value);
    return (
      <ChartContainer config={config} className="aspect-auto h-96 w-full">
        <ScatterChart margin={{ left: 8, right: 16, top: 8, bottom: 16 }}>
          <CartesianGrid />
          <XAxis
            type="number"
            dataKey="x"
            name={spec.x}
            domain={["auto", "auto"]}
            tickFormatter={label}
            label={{ value: spec.x, position: "insideBottom", offset: -8, fontSize: 11 }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name={spec.y ?? ""}
            domain={["auto", "auto"]}
            tickFormatter={tick}
            width={56}
          />
          <ChartTooltip
            cursor={false}
            content={({ active, payload }) =>
              active && payload[0] ? (
                <Card
                  lines={[
                    [spec.x, label(Number(payload[0].payload.x))],
                    [spec.y ?? "", figure(Number(payload[0].payload.y))],
                  ]}
                />
              ) : null
            }
          />
          {legend}
          {names.map((name, index) => (
            <Scatter
              key={name}
              name={`s${index}`}
              dataKey="y"
              data={dotsOf(answer, name)}
              fill={colorOf(name, index)}
              fillOpacity={0.65}
              isAnimationActive={false}
            />
          ))}
        </ScatterChart>
      </ChartContainer>
    );
  }
  const data = barsOf(answer, spec);
  if (spec.kind === "line")
    return (
      <ChartContainer config={config} className="aspect-auto h-96 w-full">
        <LineChart data={data} margin={{ left: 8, right: 16, top: 8, bottom: 8 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="label" minTickGap={24} />
          <YAxis tickFormatter={tick} width={56} />
          <ChartTooltip content={<ChartTooltipContent />} />
          {legend}
          {names.map((name, index) => (
            <Line
              key={name}
              dataKey={`s${index}`}
              stroke={`var(--color-s${index})`}
              strokeWidth={3}
              // The dots show where there is a value, and the line where there is none.
              dot={data.length <= 40}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ChartContainer>
    );
  // The names of categories are long, so their bars lie on the side.
  const lying = answer.axis === "category";
  const stacked = isAdded(spec);
  const outline = data.length > 40 ? 1 : 2;
  return (
    <ChartContainer
      config={config}
      className={lying ? "aspect-auto w-full" : "aspect-auto h-96 w-full"}
      {...(lying ? { style: tall(data.length, stacked ? 1 : names.length) } : {})}
    >
      <BarChart
        data={data}
        layout={lying ? "vertical" : "horizontal"}
        margin={{ left: 8, right: 24, top: 8, bottom: 8 }}
        barCategoryGap={spec.kind === "histogram" ? 1 : "15%"}
      >
        <CartesianGrid vertical={lying} horizontal={!lying} />
        {lying ? (
          <>
            <XAxis type="number" tickFormatter={tick} {...AXIS} />
            <YAxis type="category" dataKey="label" width={130} interval={0} tick={<PlaceTick />} {...AXIS} />
          </>
        ) : (
          <>
            <XAxis dataKey="label" minTickGap={16} tickLine={false} />
            <YAxis tickFormatter={tick} width={56} />
          </>
        )}
        <ChartTooltip content={<ChartTooltipContent />} />
        {legend}
        {names.map((name, index) => (
          <Bar
            key={name}
            dataKey={`s${index}`}
            fill={`var(--color-s${index})`}
            stroke="var(--border)"
            strokeWidth={outline}
            maxBarSize={lying ? 20 : 64}
            isAnimationActive={false}
            {...(stacked ? { stackId: "all" } : {})}
          />
        ))}
      </BarChart>
    </ChartContainer>
  );
}

/** A name beside its bar, cut where it would leave the chart. */
function PlaceTick({ x = 0, y = 0, payload }: { x?: number; y?: number; payload?: { value: string } }) {
  const text = payload?.value ?? "";
  return (
    <text x={x} y={y} dy={4} textAnchor="end" className="fill-muted-foreground font-mono text-[0.6875rem]">
      <title>{text}</title>
      {text.length > 18 ? `${text.slice(0, 17)}…` : text}
    </text>
  );
}

const Card = ({ title, lines }: { title?: string; lines: [string, string][] }) => (
  <div className="grid min-w-32 gap-1 rounded-lg border border-border bg-secondary-background px-2.5 py-1.5 text-xs shadow-xs">
    {title && <div className="font-medium">{title}</div>}
    {lines.map(([name, value]) => (
      <div key={name} className="flex justify-between gap-4">
        <span className="text-muted-foreground">{name}</span>
        <span className="font-mono font-medium tabular-nums">{value}</span>
      </div>
    ))}
  </div>
);

/** One box: the middle half of the values, its median, and lines to the last values that are no outliers. */
function BoxShape({ x, y, width, height, payload }: BarShapeProps) {
  const { low, high, q25, median, q75 } = payload as unknown as Box;
  const at = (value: number) => Number(x) + (high > low ? (value - low) / (high - low) : 0.5) * Number(width);
  const top = Number(y) + Number(height) / 2 - 8;
  const middle = top + 8;
  return (
    <g stroke="var(--foreground)" strokeWidth={2}>
      <line x1={at(low)} x2={at(high)} y1={middle} y2={middle} />
      <line x1={at(low)} x2={at(low)} y1={middle - 4} y2={middle + 4} />
      <line x1={at(high)} x2={at(high)} y1={middle - 4} y2={middle + 4} />
      <rect
        x={at(q25)}
        y={top}
        width={Math.max(at(q75) - at(q25), 2)}
        height={16}
        fill="var(--chart-2)"
        stroke="var(--border)"
      />
      <line x1={at(median)} x2={at(median)} y1={top} y2={top + 16} stroke="var(--card)" strokeWidth={3} />
    </g>
  );
}

function Boxes({ spec, boxes }: { spec: ChartSpec; boxes: Box[] }) {
  return (
    <ChartContainer config={{}} className="aspect-auto w-full" style={tall(boxes.length)}>
      <BarChart data={boxes} layout="vertical" margin={{ left: 8, right: 24, top: 8, bottom: 16 }}>
        <CartesianGrid horizontal={false} />
        <XAxis
          type="number"
          domain={["auto", "auto"]}
          tickFormatter={tick}
          label={{ value: spec.y, position: "insideBottom", offset: -8, fontSize: 11 }}
          {...AXIS}
        />
        <YAxis type="category" dataKey="label" width={130} interval={0} tick={<PlaceTick />} {...AXIS} />
        <ChartTooltip
          content={({ active, payload }) => {
            const box = active ? (payload[0]?.payload as Box | undefined) : undefined;
            return box ? (
              <Card
                title={box.label}
                lines={[
                  ["Largest without outliers", figure(box.high)],
                  ["Upper quarter from", figure(box.q75)],
                  ["Median", figure(box.median)],
                  ["Lower quarter up to", figure(box.q25)],
                  ["Smallest without outliers", figure(box.low)],
                ]}
              />
            ) : null;
          }}
        />
        <Bar dataKey="range" shape={BoxShape} isAnimationActive={false} />
      </BarChart>
    </ChartContainer>
  );
}

/** What the chart leaves out. A part of the rows is never mistaken for all of them. */
export function chartNote(answer: ChartCreateOutput): string {
  const notes = [`${count(answer.rows)} rows`];
  if (answer.drawn !== null && answer.drawn < answer.rows) notes.push(`${count(answer.drawn)} of them drawn`);
  if (answer.left_out > 0)
    notes.push(`the first ${count(answer.places.length)} of ${count(answer.places.length + answer.left_out)} values`);
  return notes.join(" · ");
}
