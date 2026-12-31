import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { type CSSProperties, useMemo } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  type BarShapeProps,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartCreateOutput } from "@/shared/api";
import { count, figure, share } from "@/shared/lib/format";
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@datenstrecke/ui/components/chart";

import { barsOf, type Box, boxesOf, dotsOf, logAxis, placeLabel, trendOf } from "../model/shape";
import { type ChartSpec, isAdded, MEASURES, type Reference } from "../model/spec";
import { colorOf } from "./colors";
import { HeatMap } from "./HeatMap";
import { NumberCard } from "./NumberCard";
import { PlotCard } from "./PlotCard";

const AXIS = { tickLine: false, axisLine: false } as const;
const tick = (value: number | string) => (typeof value === "number" ? figure(value) : value);
const percent = (value: number) => `${Math.round(value * 100)}%`;
const LINE = 28;
/** The letters of a name that fit beside a bar. */
const LETTERS = 18;
/** The room for the names beside the bars. Short ones leave more of it to the chart. */
const besides = (labels: string[]) => Math.min(Math.max(...labels.map((label) => label.length), 1), LETTERS) * 6.7 + 12;

/** A chart whose rows are the places. It grows with them, and long names stay readable. */
const tall = (places: number, lines = 1) =>
  ({ "--tall": `${Math.max(places * Math.max(LINE, lines * 14 + 8), 80) + 56}px` }) as CSSProperties;
/** In a tile, a chart takes the height that is there. Only one with many rows takes more, and the tile scrolls. */
const FILL = { chart: "h-64 @2xl:h-full", rows: "h-(--tall) @2xl:h-[max(100%,var(--tall))]" };

type Props = {
  spec: ChartSpec;
  answer: ChartCreateOutput;
  /** How tall a chart is that does not grow with its places. */
  height?: string;
  /** Whether it fills the tile of a report, once the page has the room for tiles. */
  fill?: boolean;
};

export function ChartPlot({ spec, answer, height = "h-96", fill = false }: Props) {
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
  const size = cn("aspect-auto w-full", fill ? FILL.chart : height);
  const rows = cn("aspect-auto w-full", fill ? FILL.rows : "h-(--tall)");
  if (spec.kind === "figure") return <NumberCard trend={trendOf(answer, spec)} goal={spec.references?.[0]} />;
  if (spec.kind === "heatmap") return <HeatMap spec={spec} answer={answer} fill={fill} />;
  if (spec.kind === "box") return <Boxes spec={spec} boxes={boxesOf(answer)} className={rows} />;
  if (spec.kind === "scatter") {
    const time = answer.axis === "time";
    const label = (value: number) =>
      time ? placeLabel(new Date(value).toISOString(), { ...answer, every: "day" }) : figure(value);
    return (
      <ChartContainer config={config} className={size}>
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
            {...scaleOf(
              spec,
              answer.points.map((point) => point.y),
            )}
          />
          <ChartTooltip
            cursor={false}
            content={({ active, payload }) =>
              active && payload[0] ? (
                <PlotCard
                  lines={[
                    [spec.x, label(Number(payload[0].payload.x))],
                    [spec.y ?? "", figure(Number(payload[0].payload.y))],
                  ]}
                />
              ) : null
            }
          />
          {legend}
          {linesOf(spec.references, "y")}
          {names.map((name, index) => (
            <Scatter
              key={name}
              name={`s${index}`}
              dataKey="y"
              data={dotsOf(answer, name).filter((dot) => !spec.log || dot.y > 0)}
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
  const values = data.flatMap((row) => names.map((_, index) => row[`s${index}`] ?? null));
  const scale = scaleOf(spec, values);
  const shares = spec.share && isAdded(spec);
  const tooltip = <ChartTooltip content={shares ? <Shares names={names} /> : <ChartTooltipContent />} />;
  if (spec.kind === "area") {
    const stacked = isAdded(spec);
    return (
      <ChartContainer config={config} className={size}>
        <AreaChart
          data={data}
          margin={{ left: 8, right: 16, top: 8, bottom: 8 }}
          {...(shares ? { stackOffset: "expand" as const } : {})}
        >
          <CartesianGrid vertical={false} />
          <XAxis dataKey="label" minTickGap={24} />
          <YAxis tickFormatter={shares ? percent : tick} width={56} />
          {tooltip}
          {legend}
          {names.map((name, index) => (
            <Area
              key={name}
              dataKey={`s${index}`}
              stroke={`var(--color-s${index})`}
              strokeWidth={2}
              fill={`var(--color-s${index})`}
              // Areas that lie on each other have to let each other through.
              fillOpacity={stacked ? 0.75 : 0.15}
              connectNulls
              isAnimationActive={false}
              {...(stacked ? { stackId: "all" } : {})}
            />
          ))}
          {linesOf(spec.references, "y")}
        </AreaChart>
      </ChartContainer>
    );
  }
  if (spec.kind === "line")
    return (
      <ChartContainer config={config} className={size}>
        <LineChart data={data} margin={{ left: 8, right: 16, top: 8, bottom: 8 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="label" minTickGap={24} />
          <YAxis tickFormatter={tick} width={56} {...scale} />
          {tooltip}
          {legend}
          {linesOf(spec.references, "y")}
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
      className={lying ? rows : size}
      {...(lying ? { style: tall(data.length, stacked ? 1 : names.length) } : {})}
    >
      <BarChart
        data={data}
        layout={lying ? "vertical" : "horizontal"}
        margin={{ left: 8, right: 24, top: 8, bottom: 8 }}
        barCategoryGap={spec.kind === "histogram" ? 1 : "15%"}
        {...(shares ? { stackOffset: "expand" as const } : {})}
      >
        <CartesianGrid vertical={lying} horizontal={!lying} />
        {lying ? (
          <>
            <XAxis type="number" tickFormatter={shares ? percent : tick} {...AXIS} {...scale} />
            <YAxis
              type="category"
              dataKey="label"
              width={besides(data.map((row) => row.label))}
              interval={0}
              tick={<PlaceTick />}
              {...AXIS}
            />
          </>
        ) : (
          <>
            <XAxis dataKey="label" minTickGap={16} tickLine={false} />
            <YAxis tickFormatter={shares ? percent : tick} width={56} {...scale} />
          </>
        )}
        {tooltip}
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
        {linesOf(spec.references, lying ? "x" : "y")}
      </BarChart>
    </ChartContainer>
  );
}

/** What an axis needs to be logarithmic. */
function scaleOf(spec: ChartSpec, values: (number | null)[]) {
  const axis = spec.log ? logAxis([...values, ...(spec.references ?? []).map((line) => line.value)]) : null;
  return axis ? { scale: "log" as const, domain: axis.domain, ticks: axis.ticks, allowDataOverflow: true } : {};
}

/** The lines across a chart, on the axis of what is measured. */
const linesOf = (references: Reference[] = [], axis: "x" | "y") =>
  references.map(({ value, label }, index) => (
    <ReferenceLine
      // Two lines can stand at the same place.
      key={`${value} ${index}`}
      {...(axis === "x" ? { x: value } : { y: value })}
      ifOverflow="extendDomain"
      stroke="var(--foreground)"
      strokeWidth={2}
      strokeDasharray="6 4"
      label={{
        value: label ? `${label}: ${figure(value)}` : figure(value),
        // Below a level line, because the highest one can be the upper edge of the chart.
        position: "insideTopRight",
        fill: "var(--foreground)",
        fontSize: 11,
        fontWeight: 700,
        // An edge in the color of the card, so that it can be read on top of what is drawn.
        style: { paintOrder: "stroke", stroke: "var(--card)", strokeWidth: 4 },
      }}
    />
  ));

/** The values at one place with their part of the whole. */
function Shares({
  active,
  label,
  payload,
  names,
}: {
  active?: boolean;
  label?: string;
  payload?: { payload?: Record<string, number | null> }[];
  names: string[];
}) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  const values = names.map((_, index) => row[`s${index}`] ?? 0);
  const total = values.reduce((sum, value) => sum + value, 0);
  return (
    <PlotCard
      title={label ?? ""}
      lines={names.map((name, index) => [
        name,
        `${share(values[index] ?? 0, total)} · ${figure(values[index] ?? 0)}`,
        colorOf(name, index),
      ])}
    />
  );
}

/** A name beside its bar, cut where it would leave the chart. */
function PlaceTick({ x = 0, y = 0, payload }: { x?: number; y?: number; payload?: { value: string } }) {
  const text = payload?.value ?? "";
  return (
    <text x={x} y={y} dy={4} textAnchor="end" className="fill-muted-foreground font-mono text-[0.6875rem]">
      <title>{text}</title>
      {text.length > LETTERS ? `${text.slice(0, LETTERS - 1)}…` : text}
    </text>
  );
}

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

function Boxes({ spec, boxes, className }: { spec: ChartSpec; boxes: Box[]; className: string }) {
  return (
    <ChartContainer config={{}} className={className} style={tall(boxes.length)}>
      <BarChart data={boxes} layout="vertical" margin={{ left: 8, right: 24, top: 8, bottom: 16 }}>
        <CartesianGrid horizontal={false} />
        <XAxis
          type="number"
          domain={["auto", "auto"]}
          tickFormatter={tick}
          label={{ value: spec.y, position: "insideBottom", offset: -8, fontSize: 11 }}
          {...AXIS}
          {...scaleOf(
            spec,
            boxes.flatMap((box) => [box.low, box.high]),
          )}
        />
        <YAxis
          type="category"
          dataKey="label"
          width={besides(boxes.map((box) => box.label))}
          interval={0}
          tick={<PlaceTick />}
          {...AXIS}
        />
        <ChartTooltip
          content={({ active, payload }) => {
            const box = active ? (payload[0]?.payload as Box | undefined) : undefined;
            return box ? (
              <PlotCard
                title={box.label}
                lines={[
                  [t`Largest without outliers`, figure(box.high)],
                  [t`Upper quarter from`, figure(box.q75)],
                  [t`Median`, figure(box.median)],
                  [t`Lower quarter up to`, figure(box.q25)],
                  [t`Smallest without outliers`, figure(box.low)],
                ]}
              />
            ) : null;
          }}
        />
        <Bar dataKey="range" shape={BoxShape} isAnimationActive={false} />
        {linesOf(spec.references, "x")}
      </BarChart>
    </ChartContainer>
  );
}

/** What the chart leaves out. A part of the rows is never mistaken for all of them. */
export function chartNote(answer: ChartCreateOutput): string {
  const notes = [t`${count(answer.rows)} rows`];
  if (answer.drawn !== null && answer.drawn < answer.rows) notes.push(t`${count(answer.drawn)} of them drawn`);
  if (answer.left_out > 0)
    notes.push(t`the first ${count(answer.places.length)} of ${count(answer.places.length + answer.left_out)} values`);
  const down = answer.row_axis;
  if (down && down.left_out > 0)
    notes.push(t`the first ${count(down.places.length)} of ${count(down.places.length + down.left_out)} rows of cells`);
  return notes.join(" · ");
}
