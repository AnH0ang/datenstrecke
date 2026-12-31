/** Where the files name a column, and small edits that give it another name. */
import { t } from "@lingui/core/macro";
import { type Document, isMap, isScalar } from "yaml";

import type { Files, FlowGraph, FlowNode, Value } from "./graph";
import { isSingle } from "./ports";
import { sqlRename } from "./sql";
import { keyOf, type Path, textEdit, valueCreate, valueMerge } from "./yaml";

/** One place that names a column, with what it says before and after. Nothing is written until it is applied. */
export type ColumnEdit = {
  node: string;
  file: string;
  /** Which part of the node it is, in words. */
  label: string;
  before: string;
  after: string;
  /** From the top of the file. */
  path: Path;
} & ({ value: unknown } | { key: string });

/** `name` is a column, `sql` an expression with columns, `new` the name of a column that is made here. */
type Mode = "name" | "sql" | "new" | "code" | "other";
/** What a text or the items of a list are, and what the keys and the values of a mapping are. */
type Rule = { text?: Mode; keys?: Mode; values?: Mode };
/** Which columns a step may name: the ones of its own table, or the ones of the table that it joins. */
export type Side = "here" | "there";

const OTHER: Rule = { text: "other", keys: "other", values: "other" };
/**
 * What the fields hold. Any field that is not here holds columns when it is a text or a list, which is right for
 * most ops, so that a new one often needs no entry.
 */
const RULES: Record<string, Rule> = {
  filter: { text: "sql" },
  expr: { text: "sql" },
  sort: { text: "sql" },
  with_columns: { keys: "new", values: "sql" },
  agg: { keys: "new", values: "sql" },
  rename: { keys: "name", values: "new" },
  cast: { keys: "name", values: "other" },
  accepted_values: { keys: "name", values: "other" },
  schema: { keys: "name", values: "other" },
  bounds: { keys: "name" },
  columns: { text: "name", keys: "name", values: "other" },
  types: { keys: "name", values: "other" },
  variable_name: { text: "new" },
  value_name: { text: "new" },
  // What a filter and a case say about a row, and the values that they give.
  where: { text: "sql" },
  if: { text: "sql" },
  // A value is a text, or an expression in a mapping.
  then: { text: "other" },
  otherwise: { text: "other" },
  // How a join compares, and what the steps of time and the items of a list become.
  ...Object.fromEntries(["is", "every", "fill", "take", "separator"].map((name) => [name, OTHER])),
  expression: { text: "sql" },
  into: { text: "new" },
  count: { text: "new" },
  add: { keys: "new" },
  file_column: { text: "new" },
  code: { text: "code" },
  params: { text: "name", keys: "other", values: "name" },
  monotonic: { keys: "name", values: "other" },
  prepare: { keys: "name", values: "other" },
  ...Object.fromEntries(
    (
      "type description comment color group inputs outputs rebuild enabled pool timeout retries " +
      "function estimator algorithm metric metrics seed task tune rows " +
      "preset algorithms ensemble balance calibrate interval " +
      "horizon gap holidays missing season lags windows blend backtests history " +
      "with how suffix keep value strategy tolerance on_columns aggregate limit " +
      "severity approval row_count against measure max_psi max_age dataset owner tags trust instead " +
      "connection path table request format options refresh mode stored incremental " +
      "name rest unmatched unmatched_with method factor action edges equal quantiles labels decimals min max " +
      "find match ignore_case trim single_spaces accents case empty pattern salt first last character formats " +
      "parts prefix unit within threshold fields fraction"
    )
      .split(" ")
      .map((name) => [name, OTHER]),
  ),
};

/** Fields that mean something else in one op or check than in the others. */
const IN_OP: Record<string, Record<string, Rule>> = {
  across: { columns: {} },
  clean_text: { columns: {} },
  clip: { columns: {} },
  date_diff: { from: { text: "sql" }, to: { text: "sql" } },
  // Its values are columns of the other dataset, which a rename in this one does not reach.
  exists_in: { columns: { keys: "name", values: "new" } },
  fill_null: { columns: {} },
  hash: { columns: {} },
  map_values: { to: OTHER },
  mask: { columns: {} },
  outliers: { columns: {} },
  parse_dates: { columns: {}, to: OTHER },
  replace: { columns: {}, to: OTHER },
  resample: { values: { keys: "name" } },
  round: { columns: {} },
  scale: { columns: {} },
  sort: { order: { text: "sql" } },
  split_column: { by: OTHER },
  top: { order: { text: "sql" } },
  transpose: { columns: OTHER },
  url_parts: { params: OTHER },
  window: { order: { text: "sql" } },
};
/** Fields of a join that name columns of the other table. `by` has to be there on both sides. */
const THERE: Record<string, string[]> = {
  join_area: ["area"],
  join_fuzzy: ["to"],
  join_near: ["to"],
};

const plain = (value: unknown): value is Value => typeof value === "object" && value !== null && !Array.isArray(value);

/** Which part of a node a path leads to, such as `Step 2 · join`. */
function labelOf(path: Path): string {
  const [field = "", index = "", kind = ""] = path.map(String);
  if (field === "ops") return t`Step ${Number(index) + 1} · ${kind}`;
  if (field === "checks") return t`Check · ${kind}`;
  return { columns: t`Description`, types: t`Column`, values: t`Column`, query: "SQL", code: t`Code` }[field] ?? field;
}

type Look = {
  names: Map<string, string>;
  /** Whether a column that is made under the name counts as well. */
  made: boolean;
  /** Only the columns of one side of a join. Without it, both. */
  side?: Side;
};

const START = (node: FlowNode): Path => [node.role === "dataset" ? "datasets" : "transforms", node.name];
const inCode = (code: string, names: Map<string, string>) =>
  code.replaceAll(/(["'])((?:(?!\1)[^\\\n])*)\1/g, (text, quote: string, inner: string) => {
    const to = names.get(inner);
    return to === undefined ? text : `${quote}${to}${quote}`;
  });

/** Every place under a value of a node that names one of the columns. `path` leads from the node to the value. */
export function editsIn(node: FlowNode, value: unknown, path: Path, look: Look): ColumnEdit[] {
  const { names, made } = look;
  const found: ColumnEdit[] = [];
  const at = (inner: Path) => ({
    node: node.name,
    file: node.file,
    label: labelOf(inner),
    path: [...START(node), ...inner],
  });
  const text = (item: string, mode: Mode, inner: Path) => {
    if (mode === "other" || (mode === "new" && !made)) return;
    const after =
      mode === "sql" ? sqlRename(item, names) : mode === "code" ? inCode(item, names) : (names.get(item) ?? item);
    if (after !== item) found.push({ ...at(inner), before: item, after, value: after });
  };
  const walk = (item: unknown, rule: Rule, inner: Path) => {
    if (typeof item === "string") return text(item, rule.text ?? "name", inner);
    if (Array.isArray(item)) {
      item.forEach((entry, index) => {
        if (typeof entry === "string") text(entry, rule.text ?? "name", [...inner, index]);
        else if (plain(entry)) fields(entry, [...inner, index]);
      });
      return undefined;
    }
    if (!plain(item)) return undefined;
    if (!rule.keys && !rule.values) return fields(item, inner);
    for (const [key, entry] of Object.entries(item)) {
      const to = rule.keys === "name" || (rule.keys === "new" && made) ? names.get(key) : undefined;
      if (to !== undefined) found.push({ ...at([...inner, key]), before: key, after: to, key: to });
      if (typeof entry === "string") text(entry, rule.values ?? "other", [...inner, key]);
      // The new columns of a window, each with the column that it is computed from.
      else if (plain(entry) && !rule.values) fields(entry, [...inner, key]);
    }
    return undefined;
  };
  const fields = (item: Value, inner: Path) => {
    // The conditions of a join compare a column here with one there.
    const there = inner.at(-2) === "where" ? ["to"] : THERE[opOf(node, inner)];
    for (const [key, entry] of Object.entries(item)) {
      if (there && look.side && there.includes(key) !== (look.side === "there")) continue;
      walk(entry, ruleOf(node, key, inner), [...inner, key]);
    }
  };
  const last = path.at(-1);
  if (typeof last === "string") walk(value, ruleOf(node, last, path.slice(0, -1)), path);
  else if (plain(value)) fields(value, path);
  return found;
}

/** The op or the check whose fields stand under a path. */
const opOf = (node: FlowNode, inner: Path): string =>
  (inner[0] === "ops" || inner[0] === "checks") && inner.length === 3
    ? String(inner[2])
    : !inner.length && isSingle(node.type)
      ? node.type
      : "";

function ruleOf(node: FlowNode, key: string, inner: Path): Rule {
  const own = IN_OP[opOf(node, inner)]?.[key];
  if (own) return own;
  if (inner.length === 0) {
    // The query of a dataset runs in its database, which knows nothing of a new name.
    if (key === "query") return node.type === "sql" && node.role === "transform" ? { text: "sql" } : OTHER;
    if (key === "params" && node.type !== "python") return OTHER;
    // How many columns a model learns from. In a query, `select` is an op.
    if (key === "select") return OTHER;
    // What clusters are called. A transpose has a column there.
    if (key === "names" && node.type === "train_clusters") return OTHER;
    if (key === "values") return {};
  }
  // Inside a pivot, `values` is a column. Inside a schema check it is no field at all.
  // Inside `ops`, the name of an op is not one of its fields.
  if (inner[0] === "ops" && inner.length === 2 && !["filter", "sort", "with_columns", "rename", "cast"].includes(key))
    return {};
  return RULES[key] ?? {};
}

/** Every place in some nodes that names a column, with the edit that gives it another name. */
export const columnEdits = (graph: FlowGraph, column: string, to: string, file = ""): ColumnEdit[] =>
  graph.nodes
    .filter((node) => node.declared && (!file || node.file === file))
    .flatMap((node) => editsIn(node, node.value, [], { names: new Map([[column, to]]), made: true }));

/** Writes edits into the files. Values go first, because the new name of a key changes the way to its value. */
export function editsApply(files: Files, edits: ColumnEdit[]): Files {
  const result = { ...files };
  for (const file of new Set(edits.map((item) => item.file))) {
    const own = edits.filter((item) => item.file === file);
    const text = textEdit(files[file] ?? "", (document) => {
      for (const item of own) if ("value" in item) valueWrite(document, item.path, item.value);
      for (const item of own) if ("key" in item) keyWrite(document, item.path, item.key);
    });
    if (text !== null) result[file] = text;
  }
  return result;
}

function valueWrite(document: Document, path: Path, value: unknown) {
  const before = document.getIn(path, true);
  // A text over several lines stays one.
  if (isScalar(before) && typeof value === "string" && String(before.type).startsWith("BLOCK")) before.value = value;
  else document.setIn(path, before ? valueMerge(document, before, value, path) : valueCreate(document, value, path));
}

function keyWrite(document: Document, path: Path, to: string) {
  const entries = document.getIn(path.slice(0, -1), true);
  const pair = isMap(entries) ? entries.items.find((item) => keyOf(item) === String(path.at(-1))) : undefined;
  if (!pair || !isScalar(pair.key)) return;
  // The key itself stays, with the comment above it.
  pair.key.value = to;
  delete pair.key.source;
  delete pair.key.type;
}

/** The columns that somebody could look for: the ones of every schema, and the ones that steps name. */
export const columnsKnown = (schemas: Record<string, Record<string, string>>): string[] =>
  [...new Set(Object.values(schemas).flatMap((schema) => Object.keys(schema)))].toSorted((a, b) => a.localeCompare(b));

/** The datasets that bring a column from outside. A new name in the flow does not reach them. */
export const sourcesOf = (graph: FlowGraph, schemas: Record<string, Record<string, string>>, column: string) =>
  graph.nodes.filter((node) => node.external && !node.writer && column in (schemas[node.name] ?? {}));
