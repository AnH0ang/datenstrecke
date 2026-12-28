import { opKey, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

import { type ColumnInfo, isNumber, isTime } from "./context";

export type OpInfo = {
  title: string;
  hint: string;
  group: string;
  /** Which columns it works on. The others are not offered. */
  takes?: (type: string) => boolean;
  /** What a new one starts with. */
  start: (columns: ColumnInfo[]) => unknown;
};

const isText = (type: string) => type === "String";
const isList = (type: string) => type.startsWith("List");
const isDate = (type: string) => type.startsWith("Date");
const isPlace = (word: RegExp) => (column: ColumnInfo) => word.test(column.name);
const names = (columns: ColumnInfo[]) => columns.map((column) => column.name);
/** The first column that fits, so that a new step works at once. */
const first = (columns: ColumnInfo[], fits: (type: string) => boolean) =>
  columns.find((column) => fits(column.type))?.name ?? "";
const one = (columns: ColumnInfo[], fits: (type: string) => boolean) =>
  names(columns.filter((column) => fits(column.type)).slice(0, 1));
/** The columns that look like latitude and longitude. */
const place = (columns: ColumnInfo[]) => [
  columns.find(isPlace(/^lat/i))?.name ?? "",
  columns.find(isPlace(/^(lon|lng)/i))?.name ?? "",
];

/** The ops in the order of the menu. */
export const OPS: Record<string, OpInfo> = {
  filter: { title: "Filter rows", group: "Rows", hint: "Keep the rows that meet a condition", start: () => "" },
  sort: { title: "Sort", group: "Rows", hint: "Order the rows", start: () => [] },
  top: {
    title: "Top rows of each group",
    group: "Rows",
    hint: "Keep the largest, newest or first rows of each group",
    start: (columns) => ({
      rows: 3,
      by: [],
      order: [`${first(columns, isNumber) || (columns[0]?.name ?? "")} DESC NULLS LAST`],
    }),
  },
  limit: { title: "Limit rows", group: "Rows", hint: "Keep the first rows", start: () => 1000 },
  sample: {
    title: "Random sample",
    group: "Rows",
    hint: "Keep some rows, or as many of each group",
    start: () => ({ rows: 1000 }),
  },
  unique: {
    title: "Remove duplicates",
    group: "Rows",
    hint: "Keep one row per key",
    start: () => ({ by: [], keep: "first" }),
  },
  drop_nulls: { title: "Drop rows with nulls", group: "Rows", hint: "Remove rows that miss a value", start: () => [] },
  with_columns: {
    title: "Add columns",
    group: "Columns",
    hint: "Compute new columns or replace old ones",
    start: () => ({ new_column: "" }),
  },
  case: {
    title: "If, then, else",
    group: "Columns",
    hint: "Give each row the value of the first condition that is true",
    start: () => ({ into: "new_column", when: [{ if: "", then: "" }] }),
  },
  map_values: {
    title: "Map values",
    group: "Columns",
    hint: "Replace the values of a column by new ones",
    start: (columns) => ({ column: first(columns, isText), to: {} }),
  },
  window: {
    title: "Window",
    group: "Columns",
    hint: "Ranks, earlier rows, running and moving values",
    start: () => ({ add: { row: { function: "row_number" } } }),
  },
  across: {
    title: "Same for many columns",
    group: "Columns",
    hint: "Compute one expression for many columns",
    start: () => ({ columns: { type: "number" }, expression: "COALESCE({column}, 0)" }),
  },
  fill_null: {
    title: "Fill nulls",
    group: "Columns",
    hint: "Replace missing values",
    start: () => ({ columns: [], value: 0 }),
  },
  select: {
    title: "Keep columns",
    group: "Columns",
    hint: "Choose columns and their order",
    start: (columns) => names(columns),
  },
  drop: { title: "Drop columns", group: "Columns", hint: "Remove columns", start: () => [] },
  rename: { title: "Rename columns", group: "Columns", hint: "Give columns new names", start: () => ({}) },
  cast: { title: "Change types", group: "Columns", hint: "Cast columns to other types", start: () => ({}) },
  unpack: {
    title: "Unpack JSON",
    group: "Columns",
    hint: "Turn the fields of objects into columns",
    takes: (type) => isText(type) || type.startsWith("Struct"),
    start: (columns) => ({ column: first(columns, (type) => type.startsWith("Struct")) || first(columns, isText) }),
  },
  from_list: {
    title: "Take from lists",
    group: "Columns",
    hint: "The length, the first item, a text, or whether an item is there",
    takes: isList,
    start: (columns) => {
      const column = first(columns, isList);
      return { column, take: "length", into: column ? `${column}_length` : "length" };
    },
  },
  round: {
    title: "Round",
    group: "Numbers",
    hint: "Round numbers",
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, (type) => type.startsWith("Float")), decimals: 1 }),
  },
  clip: {
    title: "Keep within bounds",
    group: "Numbers",
    hint: "Clip numbers that are too small or too large",
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber), min: 0 }),
  },
  bin: {
    title: "Sort into bins",
    group: "Numbers",
    hint: "Turn numbers into a few ranges",
    takes: isNumber,
    start: (columns) => ({ column: first(columns, isNumber), quantiles: 4, into: "bin" }),
  },
  scale: {
    title: "Scale",
    group: "Numbers",
    hint: "Standardize numbers, or bring them between 0 and 1",
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber) }),
  },
  outliers: {
    title: "Outliers",
    group: "Numbers",
    hint: "Mark, drop, clip or clear values that are far away",
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber) }),
  },
  clean_text: {
    title: "Clean text",
    group: "Text",
    hint: "Trim, change capitals, remove accents",
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), trim: true }),
  },
  replace: {
    title: "Find and replace",
    group: "Text",
    hint: "Replace a text or a pattern",
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), find: "" }),
  },
  split_column: {
    title: "Split a column",
    group: "Text",
    hint: "Divide a text into columns",
    takes: isText,
    start: (columns) => ({ column: first(columns, isText), by: ",", into: ["part_1", "part_2"] }),
  },
  extract: {
    title: "Extract with a pattern",
    group: "Text",
    hint: "Mark a part of a value, and get it from every row",
    takes: isText,
    start: (columns) => ({ column: first(columns, isText), pattern: "", into: ["part_1"] }),
  },
  url_parts: {
    title: "Split a web address",
    group: "Text",
    hint: "Its host, its path and its parameters as columns",
    takes: isText,
    start: (columns) => ({
      column:
        (columns.find((column) => isText(column.type) && /url|link|page|href/i.test(column.name)) ?? {}).name ?? "",
      parts: ["host", "path"],
    }),
  },
  email_parts: {
    title: "Split an e-mail address",
    group: "Text",
    hint: "Its name and its domain as columns",
    takes: isText,
    start: (columns) => ({
      column: (columns.find((column) => isText(column.type) && /mail/i.test(column.name)) ?? {}).name ?? "",
    }),
  },
  hash: {
    title: "Hash",
    group: "Text",
    hint: "Replace values by a hash, so that equal ones stay equal",
    start: (columns) => ({ columns: one(columns, isText) }),
  },
  mask: {
    title: "Mask",
    group: "Text",
    hint: "Hide the characters of a value",
    start: (columns) => ({ columns: one(columns, isText), last: 4 }),
  },
  parse_dates: {
    title: "Parse dates",
    group: "Dates and places",
    hint: "Read dates from text, with the format found for you",
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), formats: [] }),
  },
  date_parts: {
    title: "Parts of a date",
    group: "Dates and places",
    hint: "Year, month, weekday, hour and more",
    takes: isTime,
    start: (columns) => ({ column: first(columns, isTime), parts: ["year", "month"] }),
  },
  date_diff: {
    title: "Time between dates",
    group: "Dates and places",
    hint: "Days, months or hours from one date to another",
    start: (columns) => ({ from: first(columns, isTime), to: "${run.date}", unit: "day", into: "days" }),
  },
  date_shift: {
    title: "Move a date",
    group: "Dates and places",
    hint: "Days, working days or months forward or back",
    takes: isDate,
    start: (columns) => ({ column: first(columns, isDate), by: 1, unit: "working_day", into: "due" }),
  },
  distance: {
    title: "Distance",
    group: "Dates and places",
    hint: "The way between two places",
    takes: isNumber,
    start: (columns) => ({ from: place(columns), to: [0, 0], into: "distance" }),
  },
  join: {
    title: "Join",
    group: "Combine",
    hint: "Add the columns of another dataset",
    start: () => ({ with: "", on: [], how: "left" }),
  },
  join_asof: {
    title: "Join the nearest in time",
    group: "Combine",
    hint: "Join the nearest earlier or later row",
    start: () => ({ with: "", on: "", strategy: "backward" }),
  },
  join_fuzzy: {
    title: "Join similar texts",
    group: "Combine",
    hint: "Join names that are written alike, with typing errors",
    takes: isText,
    start: (columns) => ({ with: "", on: first(columns, isText), to: "" }),
  },
  join_near: {
    title: "Join places nearby",
    group: "Combine",
    hint: "Join the nearest place, or all within a distance",
    takes: isNumber,
    start: (columns) => ({ with: "", at: place(columns), to: ["", ""], within: 1 }),
  },
  join_area: {
    title: "Join the area around",
    group: "Combine",
    hint: "Find the polygon that each place lies in",
    takes: isNumber,
    start: (columns) => ({ with: "", at: place(columns), area: "" }),
  },
  concat: {
    title: "Append rows",
    group: "Combine",
    hint: "Add the rows of other datasets",
    start: () => ({ with: [], how: "vertical" }),
  },
  compare_rows: {
    title: "Compare rows",
    group: "Combine",
    hint: "Keep the rows that another dataset has too, or lacks",
    start: () => ({ with: "", keep: "both" }),
  },
  group_by: {
    title: "Group and aggregate",
    group: "Reshape",
    hint: "One row per group",
    start: () => ({ by: [], agg: { rows: "COUNT(*)" } }),
  },
  pivot: {
    title: "Pivot",
    group: "Reshape",
    hint: "Turn the values of a column into columns",
    start: () => ({ on: "", index: [], values: "", aggregate: "first" }),
  },
  unpivot: {
    title: "Unpivot",
    group: "Reshape",
    hint: "Turn columns into rows",
    start: () => ({ on: [], index: [] }),
  },
  transpose: {
    title: "Transpose",
    group: "Reshape",
    hint: "Swap rows and columns",
    start: (columns) => ({ names: first(columns, isText) }),
  },
  resample: {
    title: "Regular time steps",
    group: "Reshape",
    hint: "One row for each hour, day or month, without gaps",
    takes: isDate,
    start: (columns) => {
      const value = columns.find((column) => isNumber(column.type));
      return {
        column: first(columns, isDate),
        every: "day",
        values: value ? { [value.name]: { aggregate: "sum", fill: "zero" } } : {},
      };
    },
  },
  explode: { title: "Explode lists", group: "Reshape", hint: "One row per list item", start: () => [] },
};

/** The menu: each group with its ops. */
export const OP_GROUPS: [string, [string, OpInfo][]][] = [...new Set(Object.values(OPS).map((info) => info.group))].map(
  (group) => [group, Object.entries(OPS).filter(([, info]) => info.group === group)],
);

export const opTitle = (op: Value) => OPS[opKey(op)]?.title ?? opKey(op);

const KINDS: Record<string, string> = { number: "numbers", text: "texts", time: "dates", boolean: "true or false" };

/** Names of columns in a list or a mapping, or the rule that chooses them. */
function shown(value: unknown): string {
  if (Array.isArray(value)) return value.map((item) => textOf(item)).join(", ");
  if (typeof value !== "object" || value === null) return textOf(value);
  const { type, name, except } = value as { type?: unknown; name?: unknown; except?: unknown };
  const rule = "type" in value || "name" in value || "except" in value;
  if (!rule) return Object.keys(value).join(", ");
  const what = [KINDS[textOf(type)] ?? "columns", name ? `like ${textOf(name)}` : ""].filter(Boolean).join(" ");
  return `all ${what}${except ? ` but ${shown(except)}` : ""}`;
}

/** One line that says what a step does. */
export function opSummary(op: Value): string {
  const key = opKey(op);
  const value = op[key];
  const inner = (typeof value === "object" && value !== null ? value : {}) as Value;
  switch (key) {
    case "filter":
      return textOf(inner.where ?? value) || "No condition yet";
    case "join": {
      const conditions = Array.isArray(inner.where) ? (inner.where as Value[]).map((item) => textOf(item.column)) : [];
      const keys = [shown(inner.on ?? inner.left_on), ...conditions].filter(Boolean).join(", ");
      return `${textOf(inner.with || "?")} on ${keys || "?"} · ${textOf(inner.how, "inner")}`;
    }
    case "join_asof":
      return `${textOf(inner.with || "?")} on ${textOf(inner.on || "?")} · ${textOf(inner.strategy, "backward")}`;
    case "join_fuzzy":
      return `${textOf(inner.with || "?")} on ${textOf(inner.on || "?")} ≈ ${textOf(inner.to || "?")}`;
    case "join_near":
      return `${textOf(inner.with || "?")} ${inner.within ? `within ${textOf(inner.within)} ${textOf(inner.unit, "km")}` : "at any distance"}`;
    case "join_area":
      return `${textOf(inner.with || "?")} by ${textOf(inner.area || "?")}`;
    case "concat":
      return shown(inner.with);
    case "group_by":
      return `${shown(inner.agg)} by ${shown(inner.by) || "all rows"}`;
    case "window":
      return `${shown(inner.add)} by ${shown(inner.by) || "all rows"}`;
    case "top":
      return `${textOf(inner.rows)} by ${shown(inner.order)}${inner.by ? ` in each ${shown(inner.by)}` : ""}`;
    case "sample":
      return `${inner.fraction ? `${Number(inner.fraction) * 100} %` : `${textOf(inner.rows)} rows`}${inner.by ? ` of each ${shown(inner.by)}` : ""}`;
    case "compare_rows":
      return `${inner.keep === "only_here" ? "not in" : "also in"} ${textOf(inner.with || "?")}`;
    case "resample":
      return `${shown(inner.values)} per ${textOf(inner.every, "day")}${inner.by ? ` and ${shown(inner.by)}` : ""}`;
    case "fill_null":
      return `${shown(inner.columns)} with ${String(inner.strategy ?? inner.value)}${inner.by ? ` of each ${shown(inner.by)}` : ""}`;
    case "unique":
      return shown(inner.by) || "all columns";
    case "case":
      return textOf(inner.into);
    case "map_values":
    case "bin":
      return `${textOf(inner.column)} → ${textOf(inner.into ?? inner.column)}`;
    case "split_column":
    case "extract":
      return `${textOf(inner.column)} → ${shown(inner.into)}`;
    case "date_parts":
      return `${shown(inner.parts)} of ${textOf(inner.column)}`;
    case "date_diff":
      return `${textOf(inner.from || "?")} to ${textOf(inner.to || "?")} → ${textOf(inner.into)}`;
    case "date_shift":
      return `${textOf(inner.column || "?")} by ${textOf(inner.by)} ${textOf(inner.unit, "day").replace("_", " ")}s`;
    case "from_list":
      return `${textOf(inner.take)}${inner.take === "contains" ? ` ${textOf(inner.value)}` : ""} of ${textOf(inner.column || "?")}`;
    case "url_parts":
      return `${[shown(inner.parts), shown(inner.params)].filter(Boolean).join(", ")} of ${textOf(inner.column || "?")}`;
    case "email_parts":
      return textOf(inner.column) || "Nothing chosen yet";
    case "distance":
      return `${shown(inner.from)} to ${shown(inner.to)}`;
    case "replace":
      return `“${textOf(inner.find)}” by “${textOf(inner.to)}” in ${shown(inner.columns)}`;
    case "across":
      return `${textOf(inner.expression)} for ${shown(inner.columns)}`;
    case "unpack":
      return textOf(inner.column);
    case "transpose":
      return `by ${textOf(inner.names)}`;
    case "pivot":
      return `${shown(inner.values)} by ${textOf(inner.on)}`;
    case "unpivot":
      return shown(inner.on);
    case "limit":
      return `${textOf(value)} rows`;
    case "rename":
      return Object.entries(inner)
        .map(([from, to]) => `${from} → ${String(to)}`)
        .join(", ");
    default:
      return (inner.columns ? shown(inner.columns) : shown(value)) || "Nothing chosen yet";
  }
}
