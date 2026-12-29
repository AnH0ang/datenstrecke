import { columnKind } from "@/entities/dataset";
import type { ChartEvery, ChartKind, ChartMeasure } from "@/shared/api";

/** What a chart shows. It is a part of the address of the page, so a chart can be shared by its link. */
export type ChartSpec = {
  kind: ChartKind;
  x: string;
  y?: string;
  measure?: ChartMeasure;
  color?: string;
  every?: ChartEvery;
  bins?: number;
  limit?: number;
};
export type ColumnType = { name: string; type: string };

export const MEASURES: Record<ChartMeasure, string> = {
  count: "Number of rows",
  sum: "Sum",
  mean: "Mean",
  median: "Median",
  min: "Smallest",
  max: "Largest",
  distinct: "Different values",
};
export const EVERY: Record<ChartEvery, string> = {
  auto: "Automatic",
  hour: "Hour",
  day: "Day",
  week: "Week",
  month: "Month",
  quarter: "Quarter",
  year: "Year",
};
const KINDS: ChartKind[] = ["bar", "line", "histogram", "scatter", "box"];

/** A first chart: how the numbers of a column are spread, or how often its values occur. */
export function specStart(columns: ColumnType[]): ChartSpec | null {
  const kinds = columns.map((column) => columnKind(column.type));
  const at = [kinds.indexOf("number"), kinds.indexOf("time"), 0].find((index) => index >= 0) ?? 0;
  const column = columns[at];
  if (!column) return null;
  return { kind: columnKind(column.type) === "number" ? "histogram" : "bar", x: column.name };
}

/** A first chart of the result of a query, which has often counted already: its first number for each group or time. */
export function specResult(columns: ColumnType[]): ChartSpec | null {
  const first = (...kinds: string[]) => columns.find((column) => kinds.includes(columnKind(column.type)))?.name;
  const [time, group, y] = [first("time"), first("text", "boolean"), first("number")];
  if (!y || !(time ?? group)) return specStart(columns);
  return time ? { kind: "line", x: time, y, measure: "sum" } : { kind: "bar", x: group ?? "", y, measure: "sum" };
}

/** The chart that shows best how two columns go together. */
export function specPair(a: ColumnType, b: ColumnType): ChartSpec {
  const [first, second] = [columnKind(a.type), columnKind(b.type)];
  if (first === "time" && second === "number") return { kind: "line", x: a.name, y: b.name, measure: "mean" };
  if (second === "time" && first === "number") return { kind: "line", x: b.name, y: a.name, measure: "mean" };
  if (first === "number" && second === "number") return { kind: "scatter", x: a.name, y: b.name };
  if (second === "number") return { kind: "box", x: a.name, y: b.name };
  if (first === "number") return { kind: "box", x: b.name, y: a.name };
  return second === "time" ? { kind: "bar", x: b.name, color: a.name } : { kind: "bar", x: a.name, color: b.name };
}

/** A chart as it comes from an address, which anybody can write. The server refuses what is wrong with the columns. */
export function specRead(value: unknown): ChartSpec | undefined {
  const given = value as Partial<ChartSpec> | null | undefined;
  if (!given || typeof given !== "object" || typeof given.x !== "string") return undefined;
  const kind = KINDS.find((item) => item === given.kind);
  if (!kind) return undefined;
  const spec: ChartSpec = { kind, x: given.x };
  if (typeof given.y === "string") spec.y = given.y;
  if (typeof given.color === "string") spec.color = given.color;
  if (given.measure && given.measure in MEASURES) spec.measure = given.measure;
  if (given.every && given.every in EVERY) spec.every = given.every;
  if (typeof given.bins === "number") spec.bins = given.bins;
  if (typeof given.limit === "number") spec.limit = given.limit;
  return spec;
}

/** What is still missing before the chart can be drawn. */
export function specMissing(spec: ChartSpec): string | null {
  if (!spec.x) return "Choose a column for the axis";
  if ((spec.kind === "scatter" || spec.kind === "box") && !spec.y) return "Choose the column to compare it with";
  const measured = spec.kind === "bar" || spec.kind === "line";
  if (measured && (spec.measure ?? "count") !== "count" && !spec.y)
    return `Choose the column for: ${MEASURES[spec.measure ?? "count"].toLowerCase()}`;
  return null;
}

/** The chart in words, as its title. `every` is how long each place of a time is. */
export function specTitle({ kind, x, y, measure = "count", color }: ChartSpec, every = ""): string {
  const each = every ? `${every} of ${x}` : x;
  const by = color && kind !== "box" ? `, by ${color}` : "";
  if (kind === "scatter") return `${y} against ${x}${by}`;
  if (kind === "box") return `Spread of ${y} for each ${each}`;
  if (kind === "histogram") return `Distribution of ${x}${by}`;
  const value = measure === "count" ? MEASURES.count : `${MEASURES[measure]} of ${y}`;
  return `${value} for each ${each}${by}`;
}
