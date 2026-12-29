import { format, parseISO } from "date-fns";

import type { ChartCreateOutput } from "@/shared/api";
import { figure } from "@/shared/lib/format";

import type { ChartSpec } from "./spec";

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
  hour: "d MMM, HH:mm",
  day: "d MMM yyyy",
  week: "d MMM yyyy",
  month: "MMM yyyy",
  quarter: "QQQ yyyy",
  year: "yyyy",
};

/** The time as it stands in the data, so without what follows the seconds, which is its time zone. */
const timeOf = (place: unknown) => parseISO(String(place).slice(0, 19));

/** A place on the axis in words. */
export function placeLabel(place: unknown, { axis, step, every }: Pick<ChartCreateOutput, "axis" | "step" | "every">) {
  if (axis === "time") return format(timeOf(place), TIMES[every] ?? "d MMM yyyy, HH:mm");
  if (typeof place !== "number") return String(place);
  return step ? `${figure(place)} to ${figure(place + step)}` : figure(place);
}

/** One row per place with the value of every series. A place without rows counts as 0, and has no mean. */
export function barsOf(answer: ChartCreateOutput, spec: ChartSpec): Bar[] {
  const added = isAdded(spec);
  const found = new Map(answer.points.map((point) => [JSON.stringify([point.x, point.series]), point.y]));
  return answer.places.map((place) => {
    const row: Bar = { label: placeLabel(place, answer) };
    answer.series.forEach((series, index) => {
      row[`s${index}`] = found.get(JSON.stringify([place, series])) ?? (added ? 0 : null);
    });
    return row;
  });
}

/** Whether the values of the series add up, so that their bars stand on each other. */
export const isAdded = ({ kind, measure = "count" }: ChartSpec) =>
  kind === "histogram" || measure === "count" || measure === "sum";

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
