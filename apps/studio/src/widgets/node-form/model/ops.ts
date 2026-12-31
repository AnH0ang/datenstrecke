import { plural, t } from "@lingui/core/macro";

import { opKey, type Value } from "@/entities/flow";
import { word } from "@/shared/i18n";
import { percent, units } from "@/shared/lib/format";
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
const isPlace = (name: RegExp) => (column: ColumnInfo) => name.test(column.name);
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
  filter: { title: t`Filter rows`, group: "Rows", hint: t`Keep the rows that meet a condition`, start: () => "" },
  sort: { title: t`Sort`, group: "Rows", hint: t`Order the rows`, start: () => [] },
  top: {
    title: t`Top rows of each group`,
    group: "Rows",
    hint: t`Keep the largest, newest or first rows of each group`,
    start: (columns) => ({
      rows: 3,
      by: [],
      order: [`${first(columns, isNumber) || (columns[0]?.name ?? "")} DESC NULLS LAST`],
    }),
  },
  limit: { title: t`Limit rows`, group: "Rows", hint: t`Keep the first rows`, start: () => 1000 },
  sample: {
    title: t`Random sample`,
    group: "Rows",
    hint: t`Keep some rows, or as many of each group`,
    start: () => ({ rows: 1000 }),
  },
  unique: {
    title: t`Remove duplicates`,
    group: "Rows",
    hint: t`Keep one row per key`,
    start: () => ({ by: [], keep: "first" }),
  },
  drop_nulls: {
    title: t`Drop rows with nulls`,
    group: "Rows",
    hint: t`Remove rows that miss a value`,
    start: () => [],
  },
  with_columns: {
    title: t`Add columns`,
    group: "Columns",
    hint: t`Compute new columns or replace old ones`,
    start: () => ({ new_column: "" }),
  },
  case: {
    title: t`If, then, else`,
    group: "Columns",
    hint: t`Give each row the value of the first condition that is true`,
    start: () => ({ into: "new_column", when: [{ if: "", then: "" }] }),
  },
  map_values: {
    title: t`Map values`,
    group: "Columns",
    hint: t`Replace the values of a column by new ones`,
    start: (columns) => ({ column: first(columns, isText), to: {} }),
  },
  window: {
    title: t`Window`,
    group: "Columns",
    hint: t`Ranks, earlier rows, running and moving values`,
    start: () => ({ add: { row: { function: "row_number" } } }),
  },
  across: {
    title: t`Same for many columns`,
    group: "Columns",
    hint: t`Compute one expression for many columns`,
    start: () => ({ columns: { type: "number" }, expression: "COALESCE({column}, 0)" }),
  },
  fill_null: {
    title: t`Fill nulls`,
    group: "Columns",
    hint: t`Replace missing values`,
    start: () => ({ columns: [], value: 0 }),
  },
  select: {
    title: t`Keep columns`,
    group: "Columns",
    hint: t`Choose columns and their order`,
    start: (columns) => names(columns),
  },
  drop: { title: t`Drop columns`, group: "Columns", hint: t`Remove columns`, start: () => [] },
  rename: { title: t`Rename columns`, group: "Columns", hint: t`Give columns new names`, start: () => ({}) },
  cast: { title: t`Change types`, group: "Columns", hint: t`Cast columns to other types`, start: () => ({}) },
  unpack: {
    title: t`Unpack JSON`,
    group: "Columns",
    hint: t`Turn the fields of objects into columns`,
    takes: (type) => isText(type) || type.startsWith("Struct"),
    start: (columns) => ({ column: first(columns, (type) => type.startsWith("Struct")) || first(columns, isText) }),
  },
  from_list: {
    title: t`Take from lists`,
    group: "Columns",
    hint: t`The length, the first item, a text, or whether an item is there`,
    takes: isList,
    start: (columns) => {
      const column = first(columns, isList);
      return { column, take: "length", into: column ? `${column}_length` : "length" };
    },
  },
  round: {
    title: t`Round`,
    group: "Numbers",
    hint: t`Round numbers`,
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, (type) => type.startsWith("Float")), decimals: 1 }),
  },
  clip: {
    title: t`Keep within bounds`,
    group: "Numbers",
    hint: t`Clip numbers that are too small or too large`,
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber), min: 0 }),
  },
  bin: {
    title: t`Sort into bins`,
    group: "Numbers",
    hint: t`Turn numbers into a few ranges`,
    takes: isNumber,
    start: (columns) => ({ column: first(columns, isNumber), quantiles: 4, into: "bin" }),
  },
  scale: {
    title: t`Scale`,
    group: "Numbers",
    hint: t`Standardize numbers, or bring them between 0 and 1`,
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber) }),
  },
  outliers: {
    title: t`Outliers`,
    group: "Numbers",
    hint: t`Mark, drop, clip or clear values that are far away`,
    takes: isNumber,
    start: (columns) => ({ columns: one(columns, isNumber) }),
  },
  clean_text: {
    title: t`Clean text`,
    group: "Text",
    hint: t`Trim, change capitals, remove accents`,
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), trim: true }),
  },
  replace: {
    title: t`Find and replace`,
    group: "Text",
    hint: t`Replace a text or a pattern`,
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), find: "" }),
  },
  split_column: {
    title: t`Split a column`,
    group: "Text",
    hint: t`Divide a text into columns`,
    takes: isText,
    start: (columns) => ({ column: first(columns, isText), by: ",", into: ["part_1", "part_2"] }),
  },
  extract: {
    title: t`Extract with a pattern`,
    group: "Text",
    hint: t`Mark a part of a value, and get it from every row`,
    takes: isText,
    start: (columns) => ({ column: first(columns, isText), pattern: "", into: ["part_1"] }),
  },
  url_parts: {
    title: t`Split a web address`,
    group: "Text",
    hint: t`Its host, its path and its parameters as columns`,
    takes: isText,
    start: (columns) => ({
      column:
        (columns.find((column) => isText(column.type) && /url|link|page|href/i.test(column.name)) ?? {}).name ?? "",
      parts: ["host", "path"],
    }),
  },
  email_parts: {
    title: t`Split an e-mail address`,
    group: "Text",
    hint: t`Its name and its domain as columns`,
    takes: isText,
    start: (columns) => ({
      column: (columns.find((column) => isText(column.type) && /mail/i.test(column.name)) ?? {}).name ?? "",
    }),
  },
  hash: {
    title: t`Hash`,
    group: "Text",
    hint: t`Replace values by a hash, so that equal ones stay equal`,
    start: (columns) => ({ columns: one(columns, isText) }),
  },
  mask: {
    title: t`Mask`,
    group: "Text",
    hint: t`Hide the characters of a value`,
    start: (columns) => ({ columns: one(columns, isText), last: 4 }),
  },
  parse_dates: {
    title: t`Parse dates`,
    group: "Dates and places",
    hint: t`Read dates from text, with the format found for you`,
    takes: isText,
    start: (columns) => ({ columns: one(columns, isText), formats: [] }),
  },
  date_parts: {
    title: t`Parts of a date`,
    group: "Dates and places",
    hint: t`Year, month, weekday, hour and more`,
    takes: isTime,
    start: (columns) => ({ column: first(columns, isTime), parts: ["year", "month"] }),
  },
  date_diff: {
    title: t`Time between dates`,
    group: "Dates and places",
    hint: t`Days, months or hours from one date to another`,
    start: (columns) => ({ from: first(columns, isTime), to: "${run.date}", unit: "day", into: "days" }),
  },
  date_shift: {
    title: t`Move a date`,
    group: "Dates and places",
    hint: t`Days, working days or months forward or back`,
    takes: isDate,
    start: (columns) => ({ column: first(columns, isDate), by: 1, unit: "working_day", into: "due" }),
  },
  distance: {
    title: t`Distance`,
    group: "Dates and places",
    hint: t`The way between two places`,
    takes: isNumber,
    start: (columns) => ({ from: place(columns), to: [0, 0], into: "distance" }),
  },
  join: {
    title: t`Join`,
    group: "Combine",
    hint: t`Add the columns of another dataset`,
    start: () => ({ with: "", on: [], how: "left" }),
  },
  join_asof: {
    title: t`Join the nearest in time`,
    group: "Combine",
    hint: t`Join the nearest earlier or later row`,
    start: () => ({ with: "", on: "", strategy: "backward" }),
  },
  join_fuzzy: {
    title: t`Join similar texts`,
    group: "Combine",
    hint: t`Join names that are written alike, with typing errors`,
    takes: isText,
    start: (columns) => ({ with: "", on: first(columns, isText), to: "" }),
  },
  join_near: {
    title: t`Join places nearby`,
    group: "Combine",
    hint: t`Join the nearest place, or all within a distance`,
    takes: isNumber,
    start: (columns) => ({ with: "", at: place(columns), to: ["", ""], within: 1 }),
  },
  join_area: {
    title: t`Join the area around`,
    group: "Combine",
    hint: t`Find the polygon that each place lies in`,
    takes: isNumber,
    start: (columns) => ({ with: "", at: place(columns), area: "" }),
  },
  concat: {
    title: t`Append rows`,
    group: "Combine",
    hint: t`Add the rows of other datasets`,
    start: () => ({ with: [], how: "vertical" }),
  },
  compare_rows: {
    title: t`Compare rows`,
    group: "Combine",
    hint: t`Keep the rows that another dataset has too, or lacks`,
    start: () => ({ with: "", keep: "both" }),
  },
  group_by: {
    title: t`Group and aggregate`,
    group: "Reshape",
    hint: t`One row per group`,
    start: () => ({ by: [], agg: { rows: "COUNT(*)" } }),
  },
  pivot: {
    title: t`Pivot`,
    group: "Reshape",
    hint: t`Turn the values of a column into columns`,
    start: () => ({ on: "", index: [], values: "", aggregate: "first" }),
  },
  unpivot: {
    title: t`Unpivot`,
    group: "Reshape",
    hint: t`Turn columns into rows`,
    start: () => ({ on: [], index: [] }),
  },
  transpose: {
    title: t`Transpose`,
    group: "Reshape",
    hint: t`Swap rows and columns`,
    start: (columns) => ({ names: first(columns, isText) }),
  },
  resample: {
    title: t`Regular time steps`,
    group: "Reshape",
    hint: t`One row for each hour, day or month, without gaps`,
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
  explode: { title: t`Explode lists`, group: "Reshape", hint: t`One row per list item`, start: () => [] },
};

/** The groups of the menu, by the name that an op has for its group. */
export const OP_GROUP_TITLES: Record<string, string> = {
  Rows: t`Rows`,
  Columns: t`Columns`,
  Numbers: t`Numbers`,
  Text: t`Text`,
  "Dates and places": t`Dates and places`,
  Combine: t`Combine`,
  Reshape: t`Reshape`,
};

/** The menu: each group with its ops. */
export const OP_GROUPS: [string, [string, OpInfo][]][] = [...new Set(Object.values(OPS).map((info) => info.group))].map(
  (group) => [group, Object.entries(OPS).filter(([, info]) => info.group === group)],
);

export const opTitle = (op: Value) => OPS[opKey(op)]?.title ?? opKey(op);

const KINDS: Record<string, string> = {
  number: t`all numbers`,
  text: t`all texts`,
  time: t`all dates`,
  boolean: t`all with true or false`,
};

/** Names of columns in a list or a mapping, or the rule that chooses them. */
function shown(value: unknown): string {
  if (Array.isArray(value)) return value.map((item) => textOf(item)).join(", ");
  if (typeof value !== "object" || value === null) return textOf(value);
  const { type, name, except } = value as { type?: unknown; name?: unknown; except?: unknown };
  const rule = "type" in value || "name" in value || "except" in value;
  if (!rule) return Object.keys(value).join(", ");
  const every = KINDS[textOf(type)] ?? t`all columns`;
  const what = name ? t`${every} like ${textOf(name)}` : every;
  return except ? t`${what} but ${shown(except)}` : what;
}

const by = (what: string, order: string) => t`${what} by ${order}`;
const ofEach = (what: string, key: unknown) => (key ? t`${what} of each ${shown(key)}` : what);
const shiftOf = (steps: number, unit: string) =>
  unit === "working_day" ? plural(steps, { one: "# working day", other: "# working days" }) : units(steps, unit);

/** One line that says what a step does. */
export function opSummary(op: Value): string {
  const key = opKey(op);
  const value = op[key];
  const inner = (typeof value === "object" && value !== null ? value : {}) as Value;
  switch (key) {
    case "filter":
      return textOf(inner.where ?? value) || t`No condition yet`;
    case "join": {
      const conditions = Array.isArray(inner.where) ? (inner.where as Value[]).map((item) => textOf(item.column)) : [];
      const keys = [shown(inner.on ?? inner.left_on), ...conditions].filter(Boolean).join(", ");
      return t`${textOf(inner.with || "?")} on ${keys || "?"} · ${textOf(inner.how, "inner")}`;
    }
    case "join_asof":
      return t`${textOf(inner.with || "?")} on ${textOf(inner.on || "?")} · ${textOf(inner.strategy, "backward")}`;
    case "join_fuzzy":
      return t`${textOf(inner.with || "?")} on ${textOf(inner.on || "?")} ≈ ${textOf(inner.to || "?")}`;
    case "join_near":
      return `${textOf(inner.with || "?")} ${inner.within ? t`within ${textOf(inner.within)} ${textOf(inner.unit, "km")}` : t`at any distance`}`;
    case "join_area":
      return by(textOf(inner.with || "?"), textOf(inner.area || "?"));
    case "concat":
      return shown(inner.with);
    case "group_by":
      return by(shown(inner.agg), shown(inner.by) || t`all rows`);
    case "window":
      return by(shown(inner.add), shown(inner.by) || t`all rows`);
    case "top":
      return inner.by
        ? t`${textOf(inner.rows)} by ${shown(inner.order)} in each ${shown(inner.by)}`
        : by(textOf(inner.rows), shown(inner.order));
    case "sample":
      return ofEach(inner.fraction ? percent(Number(inner.fraction)) : t`${textOf(inner.rows)} rows`, inner.by);
    case "compare_rows":
      return inner.keep === "only_here"
        ? t`not in ${textOf(inner.with || "?")}`
        : t`also in ${textOf(inner.with || "?")}`;
    case "resample":
      return inner.by
        ? t`${shown(inner.values)} per ${word(textOf(inner.every, "day"))} and ${shown(inner.by)}`
        : t`${shown(inner.values)} per ${word(textOf(inner.every, "day"))}`;
    case "fill_null":
      return ofEach(t`${shown(inner.columns)} with ${String(inner.strategy ?? inner.value)}`, inner.by);
    case "unique":
      return shown(inner.by) || t`all columns`;
    case "case":
      return textOf(inner.into);
    case "map_values":
    case "bin":
      return `${textOf(inner.column)} → ${textOf(inner.into ?? inner.column)}`;
    case "split_column":
    case "extract":
      return `${textOf(inner.column)} → ${shown(inner.into)}`;
    case "date_parts":
      return t`${shown(inner.parts)} of ${textOf(inner.column)}`;
    case "date_diff":
      return `${t`${textOf(inner.from || "?")} to ${textOf(inner.to || "?")}`} → ${textOf(inner.into)}`;
    case "date_shift":
      return by(textOf(inner.column || "?"), shiftOf(Number(inner.by), textOf(inner.unit, "day")));
    case "from_list":
      return t`${[inner.take, inner.take === "contains" && inner.value]
        .filter(Boolean)
        .map((item) => textOf(item))
        .join(" ")} of ${textOf(inner.column || "?")}`;
    case "url_parts":
      return t`${[shown(inner.parts), shown(inner.params)].filter(Boolean).join(", ")} of ${textOf(inner.column || "?")}`;
    case "email_parts":
      return textOf(inner.column) || t`Nothing chosen yet`;
    case "distance":
      return t`${shown(inner.from)} to ${shown(inner.to)}`;
    case "replace":
      return t`“${textOf(inner.find)}” by “${textOf(inner.to)}” in ${shown(inner.columns)}`;
    case "across":
      return t`${textOf(inner.expression)} for ${shown(inner.columns)}`;
    case "unpack":
      return textOf(inner.column);
    case "transpose":
      return t`by ${textOf(inner.names)}`;
    case "pivot":
      return by(shown(inner.values), textOf(inner.on));
    case "unpivot":
      return shown(inner.on);
    case "limit":
      return t`${textOf(value)} rows`;
    case "rename":
      return Object.entries(inner)
        .map(([from, to]) => `${from} → ${String(to)}`)
        .join(", ");
    default:
      return (inner.columns ? shown(inner.columns) : shown(value)) || t`Nothing chosen yet`;
  }
}
