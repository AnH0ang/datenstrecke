import { t } from "@lingui/core/macro";

import { columnKind } from "@/entities/dataset";
import type { ChartEvery, ChartKind, ChartMeasure } from "@/shared/api";
import { word } from "@/shared/i18n";

/** A line across a chart, such as a target. */
export type Reference = { value: number; label?: string };
/**
 * What a chart shows. It is a part of the address of the page, so a chart can be shared by its link. In a report, the
 * same fields stand in its file.
 */
export type ChartSpec = {
  kind: ChartKind;
  /** Empty for a key figure, which has no axis. */
  x: string;
  y?: string;
  measure?: ChartMeasure;
  color?: string;
  /** The vertical axis of a heat map. */
  row?: string;
  every?: ChartEvery;
  bins?: number;
  limit?: number;
  share?: boolean;
  log?: boolean;
  /** Lines across the chart. A key figure is compared with the first one, its goal. */
  references?: Reference[];
  /** For a key figure: the time by which it changes. */
  trend?: string;
};
export type ColumnType = { name: string; type: string };

export const MEASURES: Record<ChartMeasure, string> = {
  count: t`Number of rows`,
  sum: t`Sum`,
  mean: t`Mean`,
  median: t`Median`,
  min: t`Smallest`,
  max: t`Largest`,
  distinct: t`Different values`,
};
export const EVERY: Record<ChartEvery, string> = {
  auto: t`Automatic`,
  hour: t`Hour`,
  day: t`Day`,
  week: t`Week`,
  month: t`Month`,
  quarter: t`Quarter`,
  year: t`Year`,
};
const KINDS: ChartKind[] = ["bar", "line", "area", "histogram", "scatter", "box", "heatmap", "figure"];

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

/** Whether a value is measured at each place, with a choice of how. */
export const isMeasured = (kind: ChartKind) => ["bar", "line", "area", "heatmap", "figure"].includes(kind);

/** Whether the values of the series add up, so that their bars stand on each other. */
export const isAdded = ({ kind, measure = "count" }: ChartSpec) =>
  kind === "histogram" || measure === "count" || measure === "sum";

/** The settings that go together with the others. The engine refuses the rest, with the same rules. */
export const allows = {
  share: (spec: ChartSpec) => ["bar", "area"].includes(spec.kind) && Boolean(spec.color) && isAdded(spec),
  log: (spec: ChartSpec) =>
    ["line", "scatter", "box"].includes(spec.kind) ||
    (["bar", "histogram"].includes(spec.kind) && !(spec.color && isAdded(spec))),
  references: (spec: ChartSpec) => spec.kind !== "heatmap" && !(spec.share && allows.share(spec)),
};

/** A changed chart without the settings that no longer fit it. */
export function specFit(spec: ChartSpec): ChartSpec {
  const { share, log, references, row, trend, ...rest } = spec;
  const fit: ChartSpec = rest;
  if (trend && spec.kind === "figure") fit.trend = trend;
  if (row && spec.kind === "heatmap") fit.row = row;
  if (share && allows.share(spec)) fit.share = true;
  if (log && allows.log(spec)) fit.log = true;
  if (references?.length && allows.references(spec)) fit.references = references;
  return fit;
}

const referencesRead = (value: unknown): Reference[] =>
  !Array.isArray(value)
    ? []
    : value.flatMap((item: Partial<Reference> | null) =>
        typeof item?.value === "number"
          ? [typeof item.label === "string" ? { value: item.value, label: item.label } : { value: item.value }]
          : [],
      );

/** A chart as it comes from an address or a file, which anybody can write. The server refuses wrong columns. */
export function specRead(value: unknown): ChartSpec | undefined {
  const given = value as Partial<ChartSpec> | null | undefined;
  if (!given || typeof given !== "object") return undefined;
  const kind = KINDS.find((item) => item === given.kind);
  if (!kind || (typeof given.x !== "string" && kind !== "figure")) return undefined;
  const spec: ChartSpec = { kind, x: given.x ?? "" };
  if (typeof given.y === "string") spec.y = given.y;
  if (typeof given.color === "string") spec.color = given.color;
  if (given.measure && given.measure in MEASURES) spec.measure = given.measure;
  if (given.every && given.every in EVERY) spec.every = given.every;
  if (typeof given.bins === "number") spec.bins = given.bins;
  if (typeof given.limit === "number") spec.limit = given.limit;
  if (typeof given.row === "string") spec.row = given.row;
  if (typeof given.trend === "string") spec.trend = given.trend;
  if (given.share === true) spec.share = true;
  if (given.log === true) spec.log = true;
  const references = referencesRead(given.references);
  if (references.length) spec.references = references;
  return spec;
}

/** What is still missing before the chart can be drawn. */
export function specMissing(spec: ChartSpec): string | null {
  if (!spec.x && spec.kind !== "figure") return t`Choose a column for the axis`;
  if (spec.kind === "heatmap" && !spec.row) return t`Choose a column for the vertical axis`;
  if ((spec.kind === "scatter" || spec.kind === "box") && !spec.y) return t`Choose the column to compare it with`;
  if (isMeasured(spec.kind) && (spec.measure ?? "count") !== "count" && !spec.y)
    return t`Choose the column for: ${MEASURES[spec.measure ?? "count"]}`;
  return null;
}

/** The chart in words, as its title. `every` is how long each place of a time is. */
export function specTitle({ kind, x, y, measure = "count", color, row, share }: ChartSpec, every = ""): string {
  const each = every ? t`${word(every)} of ${x ?? ""}` : (x ?? "");
  const colored = (title: string) => (color && kind !== "box" ? t`${title}, by ${color}` : title);
  if (kind === "scatter") return colored(t`${y ?? ""} against ${x ?? ""}`);
  if (kind === "box") return t`Spread of ${y ?? ""} for each ${each}`;
  if (kind === "histogram") return colored(t`Distribution of ${x ?? ""}`);
  const value = measure === "count" ? MEASURES.count : t`${MEASURES[measure]} of ${y ?? ""}`;
  if (kind === "figure") return value;
  if (kind === "heatmap") return t`${value} for each ${each} and ${row ?? ""}`;
  return colored(share ? t`${value} for each ${each}, as a share` : t`${value} for each ${each}`);
}
