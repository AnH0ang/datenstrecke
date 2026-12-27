/** Where the files name a column, and small edits that give it another name. */
import { type Document, isMap, isScalar } from "yaml";

import type { Files, FlowGraph, FlowNode, Value } from "./graph";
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
  columns: { text: "name", keys: "name", values: "other" },
  types: { keys: "name", values: "other" },
  variable_name: { text: "new" },
  value_name: { text: "new" },
  code: { text: "code" },
  params: { text: "name", keys: "other", values: "name" },
  monotonic: { keys: "name", values: "other" },
  ...Object.fromEntries(
    (
      "type description comment color group inputs outputs rebuild enabled pool timeout retries " +
      "function estimator metric metrics seed task into tune rows " +
      "preset algorithms ensemble balance calibrate interval " +
      "with how suffix keep value strategy tolerance on_columns aggregate limit " +
      "severity approval row_count against max_psi max_age " +
      "connection path table format options refresh mode stored"
    )
      .split(" ")
      .map((name) => [name, OTHER]),
  ),
};

const plain = (value: unknown): value is Value => typeof value === "object" && value !== null && !Array.isArray(value);

/** Which part of a node a path leads to, such as `Step 2 · join`. */
function labelOf(path: Path): string {
  const [field = "", index, kind] = path.map(String);
  if (field === "ops") return `Step ${Number(index) + 1} · ${kind}`;
  if (field === "checks") return `Check · ${kind}`;
  return { columns: "Description", types: "Column", values: "Column", query: "SQL", code: "Code" }[field] ?? field;
}

type Look = {
  names: Map<string, string>;
  /** Whether a column that is made under the name counts as well. */
  made: boolean;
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
    }
    return undefined;
  };
  const fields = (item: Value, inner: Path) => {
    for (const [key, entry] of Object.entries(item)) walk(entry, ruleOf(node, key, inner), [...inner, key]);
  };
  const last = path.at(-1);
  if (typeof last === "string") walk(value, ruleOf(node, last, path.slice(0, -1)), path);
  else if (plain(value)) fields(value, path);
  return found;
}

function ruleOf(node: FlowNode, key: string, inner: Path): Rule {
  if (inner.length === 0) {
    // The query of a dataset runs in its database, which knows nothing of a new name.
    if (key === "query") return node.type === "sql" && node.role === "transform" ? { text: "sql" } : OTHER;
    if (key === "params" && node.type !== "python") return OTHER;
    if (key === "values") return {};
  }
  // Inside a pivot, `values` is a column. Inside a schema check it is no field at all.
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
