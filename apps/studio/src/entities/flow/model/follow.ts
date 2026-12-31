/** Where a column comes from, and what comes from it. */

import { t } from "@lingui/core/macro";

import { textOf } from "@/shared/lib/text";

import { derived, featuresOf, isTable, type Known, left, partsOf, TRAINERS } from "./carry";
import { editsIn } from "./columns";
import { type FlowGraph, type FlowNode, opKey, type Slot, type Value } from "./graph";
import { DATA, isSingle, OTHER, SINGLES } from "./ports";
import { type Source, sqlFollow, type Tracked } from "./select";
import { singleOp } from "./single";
import { sqlName, sqlRename, sqlTables } from "./sql";
import type { Path } from "./yaml";

/** One place that names a column, such as `Step 2 · filter` with `amount > 0`. */
export type Place = { label: string; text: string };
/** What one transform does with one column of one of its inputs. */
export type Followed = {
  /** By output port, the columns that hold something of it. A model or an evaluation as a whole has an empty name. */
  outputs: Map<string, Tracked>;
  places: Place[];
  /** Why nothing is known about the outputs. */
  unknown: string | null;
};

/** A column of a dataset. A model or an evaluation as a whole has an empty name. */
export type Spot = { dataset: string; column: string };
type Schema = Record<string, string>;

/** A name that no column has, so that every place where a column is meant shows. */
const MARK = "\u0001";
/** How a place is called at which a model learns from a column, also when it is only one of all columns. */
export const FEATURE = t`Feature`;
/** The same for the source text of a function. */
const CODE = t`Code`;
/** The model or the evaluation as a whole. */
export const WHOLE = "";

const plain = (value: unknown): value is Value => typeof value === "object" && value !== null && !Array.isArray(value);
const list = (value: unknown): string[] =>
  Array.isArray(value) ? value.map(String) : typeof value === "string" ? [value] : [];
const marks = (tracked: Tracked) => new Map([...tracked.keys()].map((name) => [name, name + MARK]));
const inSchema = (tracked: Tracked, schema: Schema | undefined): Tracked =>
  schema ? new Map([...tracked].filter(([name]) => name in schema)) : tracked;

/** Follows one column through one transform. `column` is `WHOLE` for a model. */
export function transformFollow(
  graph: FlowGraph,
  node: FlowNode,
  port: string,
  column: string,
  known: Known,
): Followed {
  const found = follow(graph, node, port, column, known);
  // One expression can name a column twice. Code is long, and it is enough to say that the column is in it.
  const places = found.places.map(({ label, text }) => ({
    label,
    text: label === CODE ? column : text.replaceAll(/\s+/g, " ").trim(),
  }));
  return { ...found, places: [...new Map(places.map((place) => [`${place.label}\n${place.text}`, place])).values()] };
}

function follow(graph: FlowGraph, node: FlowNode, port: string, column: string, known: Known): Followed {
  const found: Followed = { outputs: new Map(), places: [], unknown: null };
  const tracked: Tracked = new Map([[column, "same"]]);
  const schemaOf = (slot: Slot | undefined) => known.schemas[slot?.data ?? ""];
  const give = (to: string, columns: Tracked | null) => {
    const slot = node.outputs.find((item) => item.port === to);
    const kept = columns && inSchema(columns, columns.has(WHOLE) ? undefined : schemaOf(slot));
    if (kept?.size) found.outputs.set(to, kept);
  };
  const named = (value: unknown, path: Path) =>
    editsIn(node, value, path, { names: marks(tracked), made: false }).map(({ label, before }) => ({
      label,
      text: before,
    }));
  switch (node.type) {
    case "sync":
      give(DATA, tracked);
      return found;
    case "split":
      found.places = named(node.value, []);
      for (const slot of node.outputs) give(slot.port, tracked);
      return found;
    case "sql": {
      const query = textOf(node.value.query);
      const tables = new Map(
        node.inputs.map((slot): [string, Source] => [
          slot.port,
          {
            tracked: slot.port === port ? tracked : new Map(),
            columns: schemaOf(slot) ? Object.keys(schemaOf(slot)!) : null,
          },
        ]),
      );
      const own = sqlTables(query, port);
      const owner = (table: string) =>
        table
          ? own.has(table) || !isTable(node, query, table)
          : !node.inputs.some((slot) => slot.port !== port && column in (schemaOf(slot) ?? {}));
      if (sqlRename(query, marks(tracked), { aliases: false, owner }) !== query)
        found.places = [{ label: "SQL", text: sqlName(column) }];
      const result = sqlFollow(query, tables);
      if (result) give(DATA, result);
      else found.unknown = t`Its SQL is not followed`;
      return found;
    }
    case "train":
    case "train_auto":
    case "train_python":
    case "train_clusters":
    case "train_anomalies":
    case "train_forecast": {
      const output = node.outputs[0];
      const learned = featuresOf(graph, output?.data ?? "", known)?.has(column) ?? false;
      found.places = named({ ...node.value, features: undefined, exclude: undefined }, []);
      if (learned) found.places.push({ label: FEATURE, text: column });
      if (output && found.places.length) give(output.port, new Map([[WHOLE, "made"]]));
      return found;
    }
    case "predict":
    case "forecast":
    case "evaluate": {
      const slot = (name: string) => node.inputs.find((item) => item.port === name);
      const model = slot("model")?.data ?? "";
      const whole = port === "model";
      const features = whole ? null : featuresOf(graph, model, known);
      const target = graph.byName[graph.byName[model]?.writer?.name ?? ""]?.value.target;
      if (features?.has(column)) found.places.push({ label: FEATURE, text: column });
      if (node.type === "evaluate") {
        if (column === target) found.places.push({ label: t`Target`, text: column });
        found.places.push(...named(node.value, []));
        if (whole || found.places.length) give(node.outputs[0]?.port ?? "", new Map([[WHOLE, "made"]]));
        return found;
      }
      const [before, after] = [schemaOf(slot(DATA)), schemaOf(node.outputs[0])];
      const rules = Array.isArray(node.value.overrides) ? node.value.overrides.filter(plain) : [];
      const ruled = rules.filter((rule) => sqlRename(textOf(rule.when), marks(tracked)) !== textOf(rule.when));
      found.places.push(...ruled.map((rule) => ({ label: t`Override`, text: textOf(rule.when) })));
      const result: Tracked = whole ? new Map() : new Map(tracked);
      if (whole || found.places.length) {
        for (const name of Object.keys(after ?? {})) if (!(name in (before ?? {}))) result.set(name, "made");
        if (!before || !after) found.unknown = t`The columns that it adds are only known after a build`;
      }
      if (!whole && model && !features) found.unknown = t`What ${model} learned from is not known from here`;
      give(DATA, result);
      return found;
    }
    case "query":
      return opsFollow(node, port, tracked, known, found, give);
    default:
      if (isSingle(node.type)) return opsFollow(node, port, tracked, known, found, give);
      found.places = named(node.value, []);
      found.unknown = t`It runs Python code, which is not followed`;
      return found;
  }
}

/** The datasets with a check that names a column: its own checks, and the ones that look up a value in it. */
export function checksNaming(graph: FlowGraph, { dataset, column }: Spot): { node: string; places: Place[] }[] {
  const names = new Map([[column, column + MARK]]);
  return graph.nodes.flatMap((node) => {
    if (node.role !== "dataset" || !Array.isArray(node.value.checks)) return [];
    const own = node.name === dataset ? { checks: node.value.checks } : {};
    const places = editsIn(node, own, [], { names, made: false }).map(({ label, before }) => ({ label, text: before }));
    for (const { exists_in: key } of node.value.checks.filter(plain))
      if (plain(key) && key.dataset === dataset && plain(key.columns) && Object.values(key.columns).includes(column))
        places.push({ label: t`Check · exists_in`, text: column });
    return places.length ? [{ node: node.name, places }] : [];
  });
}

/** Every transform type that learns from rows. */
export const isTraining = (type: string) => TRAINERS.includes(type);

function opsFollow(
  node: FlowNode,
  port: string,
  start: Tracked,
  known: Known,
  found: Followed,
  give: (to: string, columns: Tracked | null) => void,
): Followed {
  const single = isSingle(node.type);
  const ops = single ? [singleOp(node)] : Array.isArray(node.value.ops) ? node.value.ops.filter(plain) : [];
  const stages = known.ops[node.name] ?? [];
  let tracked: Tracked = port === DATA ? start : new Map();
  const aside = new Map<string, Tracked>();
  const behind = (name: string) => known.schemas[node.inputs.find((slot) => slot.port === name)?.data ?? ""];
  for (const [index, op] of ops.entries()) {
    if (op.enabled === false) continue;
    const kind = opKey(op);
    const value = op[kind];
    const inner = plain(value) ? value : {};
    const spare = SINGLES[node.type]?.spare;
    // As a transform of its own, a join names the outputs in its ports.
    const portOf = (setting: string) => (single ? (spare?.[setting] ?? "") : textOf(inner[setting]));
    const step: OpStep = {
      node,
      kind,
      value,
      inner,
      path: ["ops", index, kind],
      tracked,
      there: (name) => (name === port ? start : new Map()),
      before: stages[index],
      after: stages[index + 1],
      behind,
      label: single ? kind : t`Step ${index + 1} · ${kind}`,
    };
    if (inner.rest) aside.set(portOf("rest"), tracked);
    if (inner.unmatched) aside.set(portOf("unmatched"), tracked);
    if (inner.unmatched_with) aside.set(portOf("unmatched_with"), step.there(textOf(inner.with, OTHER)));
    const result = opFollow(step);
    found.places.push(...result.places);
    if (!result.tracked) {
      found.unknown = t`${step.label} ${result.unknown ?? ""}`;
      tracked = new Map();
      break;
    }
    tracked = inSchema(result.tracked, step.after);
  }
  for (const [name, columns] of aside) give(name, columns);
  give(DATA, tracked);
  return found;
}

type OpStep = {
  node: FlowNode;
  kind: string;
  value: unknown;
  inner: Value;
  path: Path;
  /** The followed columns of the table that the step gets. */
  tracked: Tracked;
  /** The followed columns of another input. */
  there: (port: string) => Tracked;
  /** The columns before and after the step, as far as the check knows them. */
  before: Schema | undefined;
  after: Schema | undefined;
  behind: (port: string) => Schema | undefined;
  label: string;
};
type OpResult = { tracked: Tracked | null; places: Place[]; unknown?: string };

/** The columns that a rule chooses by what they are, or null where that cannot be told from here. */
function chosen(value: unknown, tracked: Tracked, schema: Schema | undefined): string[] | null {
  if (!plain(value)) return list(value).filter((name) => tracked.has(name));
  const types: Record<string, RegExp> = {
    number: /^(U?Int|Float|Decimal)/,
    text: /^String/,
    time: /^(Date|Time|Duration)/,
    boolean: /^Boolean/,
  };
  const type = types[textOf(value.type)];
  if (type && !schema) return null;
  let name: RegExp;
  try {
    name = new RegExp(textOf(value.name), "u");
  } catch {
    return null;
  }
  const except = list(value.except);
  return [...tracked.keys()].filter(
    (column) => !except.includes(column) && name.test(column) && (!type || type.test(schema?.[column] ?? "")),
  );
}

/** Ops that keep or order rows. What they name decides which rows stay, and goes into no other column. */
const ROWS = ["filter", "sort", "top", "limit", "sample", "unique", "drop_nulls", "drop", "explode"];

/** Follows the columns through one op. */
function opFollow(step: OpStep): OpResult {
  const { node, kind, value, inner, path, tracked, before, after, label } = step;
  if (kind.startsWith("join") || kind === "concat") return joinFollow(step);
  if (kind === "compare_rows") {
    // Whether a row stays depends on every column of both sides.
    const compared = new Set([...tracked.keys(), ...step.there(textOf(inner.with, OTHER)).keys()]);
    return { tracked: new Map(tracked), places: [...compared].map((text) => ({ label, text })) };
  }
  const mention = (sql: unknown) => sqlRename(textOf(sql), marks(tracked)) !== textOf(sql);
  const places = editsIn(node, value, path, { names: marks(tracked), made: false }).map((item) => ({
    label,
    text: item.before,
  }));
  const result = left(kind, value, inner, tracked);
  /** A column that an expression gives. One that only names another column is that column. */
  const compute = (name: string, sql: unknown) => {
    const text = textOf(sql).trim();
    const alone = [...tracked.keys()].find((column) => text === column || text === sqlName(column));
    if (alone) result.set(name, tracked.get(alone)!);
    // A column that a step changes in its place stays the same column.
    else if (mention(sql)) result.set(name, tracked.has(name) && result.has(name) ? tracked.get(name)! : "made");
    else result.delete(name);
  };
  switch (kind) {
    case "with_columns":
      for (const [name, sql] of Object.entries(inner)) compute(name, sql);
      return { tracked: new Map(result), places };
    case "group_by":
      for (const [name, sql] of Object.entries(plain(inner.agg) ? inner.agg : {}))
        if (!list(inner.by).includes(name)) compute(name, sql);
      return { tracked: result, places };
    case "rename":
      for (const [from, to] of Object.entries(inner)) if (tracked.has(from)) result.set(String(to), tracked.get(from)!);
      return { tracked: result, places };
    case "window":
      for (const [name, term] of Object.entries(plain(inner.add) ? inner.add : {})) {
        const from = plain(term) && typeof term.column === "string" ? [term.column] : null;
        // A rank has no column of its own. It says where a row stands in the order.
        if (from ? tracked.has(from[0]!) : list(inner.order).some(mention)) result.set(name, "made");
        else result.delete(name);
      }
      return { tracked: result, places };
    case "resample":
      for (const name of Object.keys(plain(inner.values) ? inner.values : {}))
        if (tracked.has(name)) result.set(name, "made");
      return { tracked: result, places };
    case "date_shift": {
      const [from, into] = [textOf(inner.column), textOf(inner.into, textOf(inner.column))];
      // Without a new column, the date is changed in its place.
      if (tracked.has(from) || tracked.has(textOf(inner.by)))
        result.set(into, into === from && tracked.has(from) ? tracked.get(from)! : "made");
      else result.delete(into);
      return { tracked: result, places };
    }
    case "unpivot": {
      const on = chosen(inner.on, tracked, before);
      if (!on) return { tracked: null, places, unknown: t`chooses its columns by a rule that is not followed` };
      if (on.length) result.set(textOf(inner.value_name, "value"), "made");
      return { tracked: result, places };
    }
    case "transpose":
      return { tracked: null, places, unknown: t`swaps rows and columns, which is not followed` };
    default:
  }
  if (ROWS.includes(kind) || kind === "select" || kind === "cast") return { tracked: result, places };
  const parts = partsOf(kind, inner);
  if (typeof inner.suffix === "string" || kind === "outliers" || kind === "across" || parts.length) {
    const columns = inner.columns === undefined ? [...tracked.keys()] : chosen(inner.columns, tracked, before);
    if (!columns) return { tracked: null, places, unknown: t`chooses its columns by a rule that is not followed` };
    const names = new Map(columns.map((name) => [name, name + MARK]));
    // They are named one by one, so that a rule counts for no other column than the ones it chose.
    const fresh = derived(kind, { ...inner, columns: inner.columns === undefined ? undefined : columns }, names);
    for (const name of fresh.keys()) if (!result.has(name)) result.set(name, "made");
    if (typeof inner.prefix === "string" && places.length)
      for (const part of parts) result.set(inner.prefix + part, "made");
    return { tracked: result, places };
  }
  if (kind === "pivot") {
    // Its index stays as it is. The other two make the new columns: one their names, and one their values.
    if (![...list(inner.on), ...list(inner.values)].some((name) => tracked.has(name)))
      return { tracked: result, places };
    if (!after) return { tracked: null, places, unknown: t`makes columns that are only known after a build` };
  }
  // Any other op names its new columns in `into`, or the check knows them.
  const into = list(inner.into);
  const fresh = [...into, ...Object.keys(after ?? {}).filter((name) => before && !(name in before))];
  if (places.length) for (const name of fresh) result.set(name, "made");
  else for (const name of into) result.delete(name);
  return { tracked: result, places };
}

/** Follows the columns of both sides through a join, or through rows that are put below each other. */
function joinFollow({ kind, inner, tracked, there, before, behind, label }: OpStep): OpResult {
  if (kind === "concat") {
    const parts = [tracked, ...list(inner.with).map(there)];
    return { tracked: new Map(parts.flatMap((part) => [...part])), places: [] };
  }
  const port = textOf(inner.with, OTHER);
  const other = there(port);
  const how = textOf(inner.how, "inner");
  const same = [...(kind === "join" ? list(inner.on) : []), ...list(inner.by)];
  const [mine, theirs] =
    kind === "join"
      ? same.length
        ? [same, same]
        : [list(inner.left_on), list(inner.right_on)]
      : kind === "join_asof"
        ? [
            [...list(inner.on), ...same],
            [...list(inner.on), ...same],
          ]
        : [
            [...list(inner.on), ...list(inner.at), ...same],
            [...list(inner.to), ...list(inner.area), ...same],
          ];
  // Besides equal keys, a join can compare a column here with one or two columns there.
  const conditions = kind === "join" && Array.isArray(inner.where) ? inner.where.filter(plain) : [];
  const used = [
    ...[...mine, ...conditions.map((item) => textOf(item.column))].filter((name) => tracked.has(name)),
    ...[...theirs, ...conditions.flatMap((item) => list(item.to))].filter((name) => other.has(name)),
  ];
  const places = [...new Set(used)].map((text) => ({ label, text }));
  if (how === "semi" || how === "anti") return { tracked: new Map(tracked), places };
  const result = new Map(tracked);
  if (how === "right") mine.forEach((name) => result.delete(name));
  const suffix = textOf(inner.suffix, "_right");
  // A join by equal keys keeps one of the two columns. A join by likeness keeps both.
  const merged = kind === "join_asof" || (kind === "join" && how !== "right" && (how !== "full" || same.length > 0));
  const taken = before ?? Object.fromEntries(tracked);
  const names = behind(port) ?? Object.fromEntries(other);
  for (const [name, trace] of other) {
    const at = theirs.indexOf(name);
    if (merged && at >= 0) {
      // Of a row that only the other side has, a full join takes the key from there.
      if (how === "full") result.set(mine[at]!, trace);
    } else if (name in names)
      result.set(name in taken && !(how === "right" && mine.includes(name)) ? name + suffix : name, trace);
  }
  if (typeof inner.into === "string" || kind === "join_fuzzy" || kind === "join_near") {
    const into = textOf(inner.into, kind === "join_fuzzy" ? "similarity" : "distance");
    if (used.length && kind !== "join") result.set(into, "made");
  }
  return { tracked: result, places };
}
