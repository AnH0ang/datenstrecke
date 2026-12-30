/** What a renamed column means for everything that comes after it. */

import { t } from "@lingui/core/macro";

import { textOf } from "@/shared/lib/text";

import { type ColumnEdit, editsIn } from "./columns";
import { type FlowGraph, type FlowNode, opKey, ordered, reach, type Value } from "./graph";
import { DATA, isSingle, OTHER, SINGLES } from "./ports";
import { singleOp } from "./single";
import { sqlPasses, sqlRename, sqlTables } from "./sql";
import type { Path } from "./yaml";

type Schema = Record<string, string>;
/** What the check found while the column still had its old name. */
export type Known = { schemas: Record<string, Schema>; ops: Record<string, Schema[]> };
/** Old names to new ones, of the columns of one table. */
type Names = Map<string, string>;
/** What cannot be written by itself, and why. */
export type CarryNote = { node: string; message: string };
export type Carried = { edits: ColumnEdit[]; notes: CarryNote[] };

/** The transforms that write down which columns a model learns from. */
export const TRAINERS = ["train", "train_auto", "train_python", "train_clusters", "train_anomalies", "train_forecast"];
const NONE: Names = new Map();
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);
const only = <T>(names: Map<string, T>, kept: (name: string) => boolean): Map<string, T> =>
  new Map([...names].filter(([name]) => kept(name)));

/**
 * Follows a column of a dataset that got another name. Each transform after it is changed where it means that
 * column, until a step computes something new or leaves the column out. A join on a key that only one side renamed
 * names both sides from then on.
 */
export function columnCarry(graph: FlowGraph, dataset: string, from: string, to: string, known: Known): Carried {
  const found: Carried = { edits: [], notes: [] };
  const renamed = new Map<string, Names>([[dataset, new Map([[from, to]])]]);
  const start = graph.byName[dataset];
  if (start?.declared)
    found.edits.push(...editsIn(start, start.value, [], { names: renamed.get(dataset)!, made: false }));
  const after = reach(graph, dataset, "downstream");
  for (const node of ordered(graph)) {
    if (node.role !== "transform" || !after.has(node.name)) continue;
    const ports = new Map(
      node.inputs.flatMap((slot): [string, Names][] => {
        const names = renamed.get(slot.data);
        return names?.size ? [[slot.port, names]] : [];
      }),
    );
    if (!ports.size) continue;
    const aside = new Map<string, Names>();
    const out = transformCarry(graph, node, ports, known, found, aside);
    for (const slot of node.outputs) {
      const schema = known.schemas[slot.data];
      const names = only(aside.get(slot.port) ?? out, (name) => !schema || name in schema);
      const data = graph.byName[slot.data];
      if (!names.size || !data) continue;
      renamed.set(slot.data, names);
      if (data.declared) found.edits.push(...editsIn(data, data.value, [], { names, made: false }));
    }
  }
  return found;
}

/**
 * Changes one transform. Returns the columns of its results that have another name now. `aside` gets the ones of the
 * outputs for rows that a step leaves out, which are not the ones of the last step.
 */
function transformCarry(
  graph: FlowGraph,
  node: FlowNode,
  ports: Map<string, Names>,
  known: Known,
  found: Carried,
  aside: Map<string, Names>,
): Names {
  const main = ports.get(DATA) ?? NONE;
  const note = (message: string) => found.notes.push({ node: node.name, message });
  const own = (names: Names) => found.edits.push(...editsIn(node, node.value, [], { names, made: false }));
  if (isSingle(node.type)) return singleCarry(node, ports, known, found, aside);
  switch (node.type) {
    case "query":
      return queryCarry(node, ports, known, found, aside);
    case "sql":
      return sqlCarry(node, ports, known, found);
    case "sync":
      return main;
    case "predict":
    case "forecast":
    case "evaluate": {
      const learned = ports.get("model") ?? NONE;
      const features = featuresOf(graph, node.inputs.find((slot) => slot.port === "model")?.data ?? "", known);
      const apart = [...new Set([...main.keys(), ...learned.keys()])].filter(
        (name) => features?.has(name) && main.get(name) !== learned.get(name),
      );
      if (apart.length)
        note(t`its model has to learn from the same columns, and only one side has a new name for ${apart.join(", ")}`);
      return node.type === "evaluate" ? NONE : main;
    }
    case "split":
      own(main);
      return main;
    case "train":
    case "train_auto":
    case "train_python":
    case "train_clusters":
    case "train_anomalies":
    case "train_forecast":
      own(main);
      if (node.inputs.some((slot) => slot.port === "validation" && slot.data) && ports.size === 1)
        note(t`its inputs data and validation no longer have the same columns`);
      // What reads the model has to give it the columns that it learned from.
      return main;
    default: {
      // Code can only be followed when a name means the same in every input that has it.
      const all = [...new Set([...ports.values()].flatMap((item) => [...item.keys()]))];
      const clear: Names = new Map();
      for (const name of all) {
        const given = node.inputs.flatMap((slot) =>
          ports.get(slot.port)?.has(name) || name in (known.schemas[slot.data] ?? {})
            ? [ports.get(slot.port)?.get(name)]
            : [],
        );
        if (given[0] !== undefined && new Set(given).size === 1) clear.set(name, given[0]);
      }
      const { length } = found.edits;
      own(clear);
      const where = typeof node.value.function === "string" ? node.value.function : t`its code`;
      if (found.edits.length === length || clear.size < all.length)
        note(t`see whether ${where} uses ${all.join(", ")}, because it is not changed from here`);
      return clear;
    }
  }
}

/** The columns that a model learned from, as far as its transform says. Null for one that a function returns. */
export function featuresOf(graph: FlowGraph, model: string, known: Known): Set<string> | null {
  const writer = graph.byName[graph.byName[model]?.writer?.name ?? ""];
  if (!writer || !TRAINERS.includes(writer.type)) return null;
  const { features, exclude, target, weight, time, series, known: planned, observed } = writer.value;
  // A forecast reads what it names, and what it is about has to come along.
  if (writer.type === "train_forecast")
    return new Set([time, ...list(series), target, ...list(planned), ...list(observed)].map((name) => textOf(name)));
  if (list(features).length) return new Set(list(features));
  // What says how rows count and how they are divided is no feature by itself.
  const { by, order } = (writer.value.validation ?? {}) as Value;
  const apart = [target, weight, order, ...list(exclude), ...list(by)];
  const schema = known.schemas[writer.inputs.find((slot) => slot.port === DATA)?.data ?? ""] ?? {};
  return new Set(Object.keys(schema).filter((name) => !apart.includes(name)));
}

function sqlCarry(node: FlowNode, ports: Map<string, Names>, known: Known, found: Carried): Names {
  const before = textOf(node.value.query);
  let after = before;
  const out: Names = new Map();
  for (const [port, names] of ports) {
    const tables = sqlTables(before, port);
    // A name without a table can mean the column of another input, which still has it.
    const others = node.inputs.filter((slot) => slot.port !== port && !ports.has(slot.port));
    const shared = [...names.keys()].filter((name) => others.some((slot) => name in (known.schemas[slot.data] ?? {})));
    for (const [name, to] of names) {
      const owner = (table: string) =>
        table ? tables.has(table) || !isTable(node, before, table) : !shared.includes(name);
      after = sqlRename(after, new Map([[name, to]]), { aliases: false, owner });
      if (sqlPasses(before, name, owner)) out.set(name, to);
    }
  }
  if (after !== before)
    found.edits.push({
      node: node.name,
      file: node.file,
      label: "SQL",
      before,
      after,
      value: after,
      path: ["transforms", node.name, "query"],
    });
  return out;
}

/** Whether a name in front of a dot is one of the inputs. Otherwise it is a table that the statement itself makes. */
export const isTable = (node: FlowNode, sql: string, table: string) =>
  node.inputs.some((slot) => sqlTables(sql, slot.port).has(table));

function queryCarry(
  node: FlowNode,
  ports: Map<string, Names>,
  known: Known,
  found: Carried,
  aside: Map<string, Names>,
): Names {
  const ops = Array.isArray(node.value.ops) ? (node.value.ops as Value[]) : [];
  let names = ports.get(DATA) ?? NONE;
  ops.forEach((op, index) => {
    const kind = opKey(op);
    // A step that is left out follows the new names as well, but what comes after it reads past it.
    const off = op.enabled === false;
    const value = op[kind];
    const inner = (typeof value === "object" && value !== null && !Array.isArray(value) ? value : {}) as Value;
    const step: Step = {
      node,
      found: off ? { ...found, notes: [] } : found,
      kind,
      inner,
      names,
      ports,
      path: ["ops", index, kind],
      columns: known.ops[node.name]?.[index],
      behind: (port) => known.schemas[node.inputs.find((slot) => slot.port === port)?.data ?? ""],
    };
    const after = opCarry(step, value, aside);
    if (!off) names = after;
  });
  return names;
}

/** A transform that is one op. Its settings are its own fields, and its other table has a port of its own. */
function singleCarry(
  node: FlowNode,
  ports: Map<string, Names>,
  known: Known,
  found: Carried,
  aside: Map<string, Names>,
): Names {
  const names = ports.get(DATA) ?? NONE;
  const reads = (singleOp(node)[node.type] as Value | undefined)?.with;
  // The rows that it leaves out keep the columns of the side that they come from.
  for (const [setting, port] of Object.entries(SINGLES[node.type]?.spare ?? {}))
    aside.set(port, setting === "unmatched_with" ? (ports.get(OTHER) ?? NONE) : names);
  const step: Step = {
    node,
    found,
    kind: node.type,
    inner: reads === undefined ? node.value : { ...node.value, with: reads },
    names,
    ports,
    path: [],
    columns: known.ops[node.name]?.[0],
    behind: (port) => known.schemas[node.inputs.find((slot) => slot.port === port)?.data ?? ""],
  };
  return opCarry(step, node.value, aside);
}

/** Changes one op. Returns the renamed columns that are there after it. */
function opCarry(step: Step, value: unknown, aside: Map<string, Names>): Names {
  const { node, kind, inner, names, found, ports } = step;
  // The rows that it leaves out keep the columns that they have here.
  for (const port of [inner.rest, inner.unmatched]) if (typeof port === "string") aside.set(port, names);
  if (typeof inner.unmatched_with === "string") aside.set(inner.unmatched_with, ports.get(textOf(inner.with)) ?? NONE);
  if (kind === "join") return joinCarry(step);
  if (kind === "join_asof" || kind === "concat" || kind === "compare_rows") return sidesCarry(step);
  if (kind === "join_fuzzy" || kind === "join_near" || kind === "join_area") return alikeCarry(step);
  found.edits.push(...editsIn(node, value, step.path, { names, made: false }));
  if (kind === "with_columns")
    // A column that is computed anew under its own name is still the same column.
    for (const [name, to] of names) if (name in inner) found.edits.push(keyEdit(step, name, to));
  if (kind === "unpivot" || kind === "transpose")
    for (const [name, to] of names)
      if (kind === "transpose" ? name !== inner.names : list(inner.on).includes(name))
        found.notes.push({
          node: node.name,
          message: t`${labelOf(step)} turns the name of the column into a value, so ${name} becomes ${to} in the rows`,
        });
  return new Map([...left(kind, value, inner, names), ...derived(kind, inner, names)]);
}

/** The columns that a step makes of one other column, each with a name that ends like this. */
export const partsOf = (kind: string, inner: Value): string[] =>
  ({
    date_parts: list(inner.parts),
    url_parts: [...list(inner.parts), ...list(inner.params)],
    email_parts: ["name", "domain"],
  })[kind] ?? [];

/** New columns whose names are made from the ones of old columns, so that they change along. */
export function derived(kind: string, inner: Value, names: Names): Names {
  const found: Names = new Map();
  const add = (name: string, to: string, make: (name: string) => string) => found.set(make(name), make(to));
  for (const [name, to] of names) {
    if (inner.column === name && typeof inner.prefix !== "string")
      for (const part of partsOf(kind, inner)) add(name, to, (column) => `${column}_${part}`);
    // A rule chooses columns that are not known here, so it counts for all of them.
    if (Array.isArray(inner.columns) && !inner.columns.includes(name)) continue;
    if (inner.columns === undefined) continue;
    if (typeof inner.suffix === "string" && inner.suffix) add(name, to, (column) => column + textOf(inner.suffix));
    if (kind === "outliers" && textOf(inner.action, "mark") === "mark") add(name, to, (column) => `${column}_outlier`);
    if (kind === "across" && typeof inner.name === "string")
      add(name, to, (column) => textOf(inner.name).replaceAll("{column}", column));
  }
  return found;
}

type Step = {
  node: FlowNode;
  found: Carried;
  kind: string;
  inner: Value;
  /** The renamed columns of the table that the step gets. */
  names: Names;
  ports: Map<string, Names>;
  path: Path;
  /** The columns before the step, under their old names. */
  columns: Schema | undefined;
  /** The columns behind another input, under their old names. */
  behind: (port: string) => Schema | undefined;
};

const labelOf = (step: Step) => (step.path.length ? t`Step ${Number(step.path[1]) + 1} · ${step.kind}` : step.kind);
const placeOf = (step: Step) => ({ node: step.node.name, file: step.node.file, label: labelOf(step) });
const keyEdit = (step: Step, name: string, to: string): ColumnEdit => ({
  ...placeOf(step),
  before: name,
  after: to,
  key: to,
  path: ["transforms", step.node.name, ...step.path, name],
});

/** The renamed columns that are still there after a step. */
export function left<T>(kind: string, value: unknown, inner: Value, names: Map<string, T>): Map<string, T> {
  switch (kind) {
    // A rule in the place of a list finds columns that are not known here. What is not there after it does no harm.
    case "select":
      return Array.isArray(value) ? only(names, (name) => value.includes(name)) : names;
    case "drop":
      return Array.isArray(value) ? only(names, (name) => !value.includes(name)) : names;
    case "transpose":
      return new Map();
    case "rename":
      return only(names, (name) => !(name in inner) && !Object.values(inner).includes(name));
    case "group_by":
      return only(names, (name) => list(inner.by).includes(name));
    case "resample":
      return only(names, (name) =>
        [inner.column, ...list(inner.by), ...Object.keys((inner.values ?? {}) as Value)].includes(name),
      );
    case "pivot":
    case "unpivot":
      return only(names, (name) => list(inner.index).includes(name));
    default:
      return names;
  }
}

function joinCarry(step: Step): Names {
  const { inner, names, ports, found } = step;
  const port = textOf(inner.with);
  const other = ports.get(port) ?? NONE;
  const how = textOf(inner.how, "inner");
  const same = list(inner.on);
  const [mine, theirs] = same.length ? [same, same] : [list(inner.left_on), list(inner.right_on)];
  const [here, there] = [mine.map((key) => names.get(key) ?? key), theirs.map((key) => other.get(key) ?? key)];
  const changed = here.join("\n") !== mine.join("\n") || there.join("\n") !== theirs.join("\n");
  const split = same.length > 0 && here.join("\n") !== there.join("\n");
  if (changed && split && how === "full")
    found.notes.push({
      node: step.node.name,
      message: t`${labelOf(step)}: a full join needs the same key on both sides. Rename it in ${port} too`,
    });
  else if (changed) {
    const rest = Object.entries(inner).filter(([name]) => !["with", "on", "left_on", "right_on"].includes(name));
    const keys = same.length && !split ? { on: here } : { left_on: here, right_on: there };
    const shown = (left: string[], right: string[]) =>
      left.map((key, index) => (key === right[index] ? key : `${key} = ${right[index]}`)).join(", ");
    found.edits.push({
      ...placeOf(step),
      before: shown(mine, theirs),
      after: shown(here, there),
      path: ["transforms", step.node.name, ...step.path],
      value: { ...(step.path.length ? { with: inner.with } : {}), ...keys, ...Object.fromEntries(rest) },
    });
  }
  // These follow after the keys, because an edit of the keys writes the whole step.
  const where = [...step.path, "where"];
  found.edits.push(...editsIn(step.node, inner.where, where, { names, made: false, side: "here" }));
  found.edits.push(...editsIn(step.node, inner.where, where, { names: other, made: false, side: "there" }));
  if (how === "semi" || how === "anti") return names;
  if (how !== "right") return beside(step, port, theirs, textOf(inner.suffix, "_right"));
  // A right join keeps the key of the other side.
  const after = beside(step, port, theirs, textOf(inner.suffix, "_right"));
  mine.forEach((key) => after.delete(key));
  theirs.forEach((key, index) => there[index] !== key && after.set(key, there[index]!));
  return after;
}

/** The renamed columns after a join. The other side brings its own, with the suffix where a name is taken. */
function beside(step: Step, port: string, keys: string[], suffix: string): Names {
  const { names, ports, columns, behind } = step;
  const other = ports.get(port) ?? NONE;
  const after = new Map(names);
  const before = new Set(Object.keys(columns ?? {}));
  const now = new Set([...before].map((name) => names.get(name) ?? name));
  for (const name of Object.keys(behind(port) ?? Object.fromEntries(other))) {
    if (keys.includes(name)) continue;
    const to = other.get(name) ?? name;
    const [old, fresh] = [before.has(name) ? name + suffix : name, now.has(to) ? to + suffix : to];
    if (old !== fresh) after.set(old, fresh);
  }
  return after;
}

/** A join by likeness: some of its fields name columns here, and some name columns there. */
function alikeCarry(step: Step): Names {
  const { node, inner, names, ports, path, found } = step;
  const port = textOf(inner.with);
  const other = ports.get(port) ?? NONE;
  const needed = new Set(list(inner.by));
  for (const name of needed)
    if (names.get(name) !== other.get(name))
      found.notes.push({
        node: node.name,
        message: t`${labelOf(step)}: ${name} has another name on one side only. Rename it in ${port} too`,
      });
  const here = only(names, (name) => !needed.has(name) || other.get(name) === names.get(name));
  found.edits.push(...editsIn(node, inner, path, { names: here, made: false, side: "here" }));
  found.edits.push(...editsIn(node, inner, path, { names: other, made: false, side: "there" }));
  return beside(step, port, [], textOf(inner.suffix, "_right"));
}

/** A step that needs the same names on both sides: rows below each other, or the nearest row of another table. */
function sidesCarry(step: Step): Names {
  const { inner, names, ports, found, kind } = step;
  const others = kind === "concat" ? list(inner.with) : [textOf(inner.with)];
  const needed = kind === "join_asof" ? new Set([textOf(inner.on), ...list(inner.by)]) : null;
  for (const port of others) {
    const other = ports.get(port) ?? NONE;
    const schema = step.behind(port);
    for (const name of new Set([...names.keys(), ...other.keys()])) {
      const matters = needed ? needed.has(name) : !schema || name in schema;
      if (matters && names.get(name) !== other.get(name))
        found.notes.push({
          node: step.node.name,
          message: t`${labelOf(step)}: ${name} has another name on one side only. Rename it in ${port} too`,
        });
    }
  }
  if (!needed) return names;
  const both = only(names, (name) => !needed.has(name) || ports.get(others[0] ?? "")?.get(name) === names.get(name));
  found.edits.push(...editsIn(step.node, inner, step.path, { names: both, made: false }));
  return beside(step, others[0] ?? "", [...needed], "_right");
}

/**
 * The edits that rename a column of a dataset where it is made, or null where only its source could do it. A query
 * gets one more step, or its last one gives the new name.
 */
export function columnRename(graph: FlowGraph, dataset: string, from: string, to: string): ColumnEdit[] | null {
  const node = graph.byName[dataset];
  const base = { before: from, after: to };
  // The column of a typed table is a place that `columnCarry` finds as well.
  if (node?.typed) return [];
  const writer = graph.byName[node?.writer?.name ?? ""];
  if (writer?.type !== "query") return null;
  const ops = Array.isArray(writer.value.ops) ? (writer.value.ops as Value[]) : [];
  const end = ops.at(-1);
  const last = (end?.enabled === false ? undefined : end?.rename) as Record<string, string> | undefined;
  const source = Object.entries(last ?? {}).find(([, name]) => name === from)?.[0] ?? from;
  const index = last ? ops.length - 1 : ops.length;
  const path = ["transforms", writer.name, "ops", index, ...(last ? ["rename"] : [])];
  const value = last ? { ...last, [source]: to } : { rename: { [from]: to } };
  return [{ ...base, node: writer.name, file: writer.file, label: t`Step ${index + 1} · rename`, path, value }];
}
