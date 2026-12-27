import type { Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

type OpInfo = { title: string; hint: string; start: (columns: string[]) => unknown };

/** The 18 ops in the order of the menu, each with what a new one starts with. */
export const OPS: Record<string, OpInfo> = {
  filter: { title: "Filter rows", hint: "Keep the rows for which an expression is true", start: () => "" },
  with_columns: {
    title: "Add columns",
    hint: "Compute new columns or replace old ones",
    start: () => ({ new_column: "" }),
  },
  join: { title: "Join", hint: "Add the columns of another dataset", start: () => ({ with: "", on: [], how: "left" }) },
  group_by: {
    title: "Group and aggregate",
    hint: "One row per group",
    start: () => ({ by: [], agg: { rows: "COUNT(*)" } }),
  },
  select: { title: "Keep columns", hint: "Choose columns and their order", start: (columns) => columns },
  drop: { title: "Drop columns", hint: "Remove columns", start: () => [] },
  rename: { title: "Rename columns", hint: "Give columns new names", start: () => ({}) },
  cast: { title: "Change types", hint: "Cast columns to other types", start: () => ({}) },
  sort: { title: "Sort", hint: "Order the rows", start: () => [] },
  unique: { title: "Remove duplicates", hint: "Keep one row per key", start: () => ({ by: [], keep: "first" }) },
  drop_nulls: { title: "Drop rows with nulls", hint: "Remove rows that miss a value", start: () => [] },
  fill_null: { title: "Fill nulls", hint: "Replace missing values", start: () => ({ columns: [], value: 0 }) },
  limit: { title: "Limit rows", hint: "Keep the first rows", start: () => 1000 },
  concat: {
    title: "Append rows",
    hint: "Add the rows of other datasets",
    start: () => ({ with: [], how: "vertical" }),
  },
  join_asof: {
    title: "Join nearest",
    hint: "Join the nearest earlier or later row",
    start: () => ({ with: "", on: "", strategy: "backward" }),
  },
  pivot: {
    title: "Pivot",
    hint: "Turn the values of a column into columns",
    start: () => ({ on: "", on_columns: [], index: [], values: "", aggregate: "first" }),
  },
  unpivot: { title: "Unpivot", hint: "Turn columns into rows", start: () => ({ on: [], index: [] }) },
  explode: { title: "Explode lists", hint: "One row per list item", start: () => [] },
};

export const opKey = (op: Value) => Object.keys(op)[0] ?? "";
export const opTitle = (op: Value) => OPS[opKey(op)]?.title ?? opKey(op);

const names = (value: unknown): string =>
  Array.isArray(value) ? value.join(", ") : Object.keys((value as object | null) ?? {}).join(", ");

/** One line that says what a step does. */
export function opSummary(op: Value): string {
  const key = opKey(op);
  const value = op[key];
  const inner = (typeof value === "object" && value !== null ? value : {}) as Value;
  switch (key) {
    case "filter":
      return textOf(value || "No condition yet");
    case "join":
      return `${textOf(inner.with || "?")} on ${names(inner.on ?? inner.left_on) || "?"} · ${textOf(inner.how, "inner")}`;
    case "join_asof":
      return `${textOf(inner.with || "?")} on ${textOf(inner.on || "?")} · ${textOf(inner.strategy, "backward")}`;
    case "concat":
      return names(inner.with);
    case "group_by":
      return `${names(inner.agg)} by ${names(inner.by) || "all rows"}`;
    case "fill_null":
      return `${names(inner.columns)} with ${String(inner.strategy ?? inner.value)}`;
    case "unique":
      return names(inner.by) || "all columns";
    case "pivot":
      return `${String(inner.values)} by ${String(inner.on)}`;
    case "unpivot":
      return names(inner.on);
    case "limit":
      return `${String(value)} rows`;
    case "rename":
      return Object.entries(inner)
        .map(([from, to]) => `${from} → ${String(to)}`)
        .join(", ");
    default:
      return names(value) || "Nothing chosen yet";
  }
}
