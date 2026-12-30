import { t } from "@lingui/core/macro";
import { parseISO } from "date-fns";

import type { ChartCreateOutput } from "@/shared/api";
import { dated, figure } from "@/shared/lib/format";

import { type ChartSpec, isAdded } from "./spec";

export type Bar = { label: string; [series: `s${number}`]: number | null };
export type Box = {
  label: string;
  range: [number, number];
  low: number;
  q25: number;
  median: number;
  q75: number;
  high: number;
};
export type Dot = { x: number; y: number };

const TIMES: Record<string, string> = {
  hour: "{day}, HH:mm",
  day: "{day} yyyy",
  week: "{day} yyyy",
  month: "MMM yyyy",
  quarter: "QQQ yyyy",
  year: "yyyy",
};

/** The time as it stands in the data, so without what follows the seconds, which is its time zone. */
const timeOf = (place: unknown) => parseISO(String(place).slice(0, 19));

/** A place on the axis in words. */
export function placeLabel(place: unknown, { axis, step, every }: Pick<ChartCreateOutput, "axis" | "step" | "every">) {
  if (axis === "time") return dated(timeOf(place), TIMES[every] ?? "{day} yyyy, HH:mm");
  if (typeof place !== "number") return String(place);
  return step ? t`${figure(place)} to ${figure(place + step)}` : figure(place);
}

/** One row per place with the value of every series. A place without rows counts as 0, and has no mean. */
export function barsOf(answer: ChartCreateOutput, spec: ChartSpec): Bar[] {
  // A logarithmic axis has no place for 0.
  const shown = (value: number | null) => (spec.log && value !== null && value <= 0 ? null : value);
  const added = isAdded(spec);
  const found = new Map(answer.points.map((point) => [JSON.stringify([point.x, point.series]), point.y]));
  return answer.places.map((place) => {
    const row: Bar = { label: placeLabel(place, answer) };
    answer.series.forEach((series, index) => {
      row[`s${index}`] = shown(found.get(JSON.stringify([place, series])) ?? (added ? 0 : null));
    });
    return row;
  });
}

export function boxesOf(answer: ChartCreateOutput): Box[] {
  const found = new Map(answer.points.map((point) => [JSON.stringify(point.x), point]));
  return answer.places.flatMap((place) => {
    const point = found.get(JSON.stringify(place));
    if (!point || point.low === null || point.high === null) return [];
    const { low, high, q25, q75, y } = point;
    return [
      {
        label: placeLabel(place, answer),
        range: [low, high],
        low,
        q25: q25 ?? low,
        median: y ?? low,
        q75: q75 ?? high,
        high,
      },
    ];
  });
}

export const dotsOf = (answer: ChartCreateOutput, series: string): Dot[] =>
  answer.points.flatMap((point) =>
    point.series === series && point.y !== null
      ? [{ x: answer.axis === "time" ? timeOf(point.x).getTime() : Number(point.x), y: point.y }]
      : [],
  );

export type Cells = {
  columns: string[];
  rows: string[];
  /** By row, then by column. */
  values: (number | null)[][];
  low: number;
  high: number;
};

/** The cells of a heat map. A pair of places without rows has no value, also where rows are counted. */
export function cellsOf(answer: ChartCreateOutput): Cells {
  const down = answer.row_axis;
  const found = new Map(answer.points.map((point) => [JSON.stringify([point.x, point.row]), point.y]));
  const values = (down?.places ?? []).map((row) =>
    answer.places.map((column) => found.get(JSON.stringify([column, row])) ?? null),
  );
  const known = values.flat().filter((value) => value !== null);
  return {
    columns: answer.places.map((place) => placeLabel(place, answer)),
    rows: down ? down.places.map((place) => placeLabel(place, down)) : [],
    values,
    low: known.length ? Math.min(...known) : 0,
    high: known.length ? Math.max(...known) : 0,
  };
}

/** The ends of a logarithmic axis, and round numbers on it. Null without a number above 0. */
export function logAxis(values: (number | null)[]): { domain: [number, number]; ticks: number[] } | null {
  const known = values.filter((value) => value !== null && value > 0) as number[];
  if (!known.length) return null;
  // The smallest value is a bar too, so the axis starts below it.
  const domain: [number, number] = [Math.min(...known) / 2, Math.max(...known) * 1.2];
  const powers = Array.from({ length: 40 }, (_, index) => 10 ** (index - 20));
  const within = (steps: number[]) =>
    powers
      .flatMap((power) => steps.map((step) => Number((step * power).toPrecision(1))))
      .filter((tick) => tick >= domain[0] && tick <= domain[1]);
  const tens = within([1]);
  return { domain, ticks: tens.length >= 3 ? tens : within([1, 2, 5]) };
}

export type Trend = {
  value: number | null;
  /** The period that the value is of. Empty without a trend. */
  period: string;
  /** How the value differs from the one before, as a part of that one. */
  change: number | null;
  before: string;
  values: (number | null)[];
};

/** A key figure: its number, or the one of the last period and how that differs from the period before. */
export function trendOf(answer: ChartCreateOutput, spec: ChartSpec): Trend {
  if (!spec.trend) return { value: answer.points[0]?.y ?? null, period: "", change: null, before: "", values: [] };
  const bars = barsOf(answer, spec);
  const values = bars.map((bar) => bar.s0 ?? null);
  const [value = null, last = null] = [values.at(-1), values.at(-2)];
  return {
    value,
    period: bars.at(-1)?.label ?? "",
    // Nothing is a part of 0.
    change: value === null || !last ? null : (value - last) / Math.abs(last),
    before: bars.at(-2)?.label ?? "",
    values,
  };
}
