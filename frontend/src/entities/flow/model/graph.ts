import { t } from "@lingui/core/macro";
import { parseDocument } from "yaml";

import { word } from "@/shared/i18n";
import { textOf } from "@/shared/lib/text";

import { type Functions, type Kind, type Port, signatureOf } from "./ports";

/** The transform types that the Studio has an icon and words for. */
export type BuiltIn =
  | "query"
  | "sql"
  | "python"
  | "split"
  | "train"
  | "train_auto"
  | "train_python"
  | "train_clusters"
  | "train_anomalies"
  | "train_forecast"
  | "predict"
  | "forecast"
  | "evaluate"
  | "sync"
  | "filter"
  | "sort"
  | "top"
  | "limit"
  | "sample"
  | "unique"
  | "group_by"
  | "window"
  | "pivot"
  | "unpivot"
  | "transpose"
  | "join"
  | "join_asof"
  | "join_fuzzy"
  | "join_near"
  | "join_area"
  | "concat"
  | "compare_rows"
  | "resample";
/** One of these, or the name of a type that a plugin adds. */
export type TransformType = BuiltIn | (string & {});
export type Role = "dataset" | "transform";
export type Files = Record<string, string>;
export type Value = Record<string, unknown>;

/** A port of a transform as the canvas shows it: wired to a dataset, or still open. */
export type Slot = Port & {
  port: string;
  /** The dataset it is wired to. Empty for a port that waits for one. */
  data: string;
  /** Whether the type of the transform names the port. A port that it does not name can be renamed. */
  fixed: boolean;
};

export type FlowNode = {
  name: string;
  role: Role;
  file: string;
  /** Of a transform: its type. Of a dataset: the type of what writes it, or `input`. */
  type: string;
  /** Of a dataset: what it holds. A transform has none. */
  kind: Kind | "";
  /** The entry in the file. A dataset that only an output names has an empty one. */
  value: Value;
  /** Whether the file has an entry for it. */
  declared: boolean;
  /** Of a dataset: the transform that writes it and the port it comes from. */
  writer?: { name: string; port: string };
  /** Of a dataset: whether it lives in a connection, or in another project. */
  external: boolean;
  /** Of a dataset: whether it is one that another project shares. */
  foreign: boolean;
  /** Of a dataset: whether its rows stand in the flow, because somebody typed them in. */
  typed: boolean;
  /** Of a transform: whether a build runs it. */
  enabled: boolean;
  /** Of a transform: its input and output ports, wired or not. */
  inputs: Slot[];
  outputs: Slot[];
  /** Of a transform: whether more inputs may be named, and what they take. */
  more: Port | null;
};

/** One wire: from a dataset into a port of a transform, or from a port of a transform to a dataset. */
export type FlowEdge = { source: string; target: string; port: string; side: "in" | "out" };
/** A remark on the canvas. Its id holds the file, because every flow names its own notes. */
export type FlowNote = { id: string; file: string; name: string; text: string; near: string; color: NoteColor };
export type FlowGraph = {
  nodes: FlowNode[];
  byName: Record<string, FlowNode>;
  edges: FlowEdge[];
  flows: { file: string; description: string }[];
  notes: FlowNote[];
  /** Files whose text is not valid YAML, with the first message. */
  broken: Record<string, { message: string; line: number }>;
};

export const NOTE_COLORS = ["yellow", "blue", "green", "pink"] as const;
export type NoteColor = (typeof NOTE_COLORS)[number];
export const MANIFEST = "datenstrecke.yaml";
/** Rules of the project for the assistant and other agents. The server reads this one file and no other. */
export const AGENTS = "AGENTS.md";
export const TRANSFORM_TYPES: BuiltIn[] = [
  "query",
  "filter",
  "sort",
  "top",
  "limit",
  "sample",
  "unique",
  "group_by",
  "window",
  "pivot",
  "unpivot",
  "transpose",
  "join",
  "join_asof",
  "join_fuzzy",
  "join_near",
  "join_area",
  "concat",
  "compare_rows",
  "resample",
  "sql",
  "python",
  "split",
  "train",
  "train_auto",
  "train_python",
  "train_clusters",
  "train_anomalies",
  "train_forecast",
  "predict",
  "forecast",
  "evaluate",
  "sync",
];
/** What a new flow file holds. */
export const EMPTY_FLOW = "transforms: {}\n";

const isObject = (value: unknown): value is Value =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const names = (value: unknown): Record<string, string> =>
  isObject(value)
    ? Object.fromEntries(
        Object.entries(value).filter((entry): entry is [string, string] => typeof entry[1] === "string"),
      )
    : {};

type Parsed = { value: Value; error?: { message: string; line: number } };
const parsed = new Map<string, Parsed>();

export function fileParse(text: string): Parsed {
  const known = parsed.get(text);
  if (known) return known;
  const document = parseDocument(text, { version: "1.2" });
  const error = document.errors[0];
  const result: Parsed = error
    ? { value: {}, error: { message: error.message.split("\n")[0] ?? "", line: error.linePos?.[0].line ?? 1 } }
    : { value: (document.toJS() as Value | null) ?? {} };
  if (parsed.size > 200) parsed.clear();
  parsed.set(text, result);
  return result;
}

/** The fields that every op may have beside its own. */
export const SHARED = new Set(["enabled", "comment", "color", "group"]);

/** The key that says what an op does. */
export const opKey = (op: Value) => Object.keys(op).find((key) => !SHARED.has(key)) ?? "";

/** The key that says what a check asserts. */
export const checkKey = (check: Value) =>
  Object.keys(check).find((key) => !["severity", "tolerance"].includes(key)) ?? "";

/** The ports that the settings of a transform name, with the place where each is written. */
export function mentionsOf(value: Value): { port: string; path: (string | number)[] }[] {
  if (!Array.isArray(value.ops)) return [];
  return value.ops.flatMap((op: unknown, index) => {
    if (!isObject(op)) return [];
    // Only ops that read another input have a field `with`.
    return Object.keys(op).flatMap((key) => {
      const inner = op[key];
      if (!isObject(inner)) return [];
      if (Array.isArray(inner.with))
        return inner.with.map((item, at) => ({ port: String(item), path: ["ops", index, key, "with", at] }));
      return typeof inner.with === "string" ? [{ port: inner.with, path: ["ops", index, key, "with"] }] : [];
    });
  });
}

/** The datasets that a dataset names: what its checks compare with, and what to use instead of it. A rename follows. */
export function namingsOf(value: Value): { data: string; path: (string | number)[] }[] {
  const instead = typeof value.instead === "string" ? [{ data: value.instead, path: ["instead"] }] : [];
  if (!Array.isArray(value.checks)) return instead;
  const compared = value.checks.flatMap((check: unknown, index) => {
    if (!isObject(check)) return [];
    const { drift, exists_in: found } = check;
    if (isObject(drift) && typeof drift.against === "string" && drift.against !== "previous")
      return [{ data: drift.against, path: ["checks", index, "drift", "against"] }];
    return isObject(found) && typeof found.dataset === "string"
      ? [{ data: found.dataset, path: ["checks", index, "exists_in", "dataset"] }]
      : [];
  });
  return [...instead, ...compared];
}

export const isFlow = (path: string) => path.startsWith("flows/") && /\.ya?ml$/.test(path);
export const flowName = (path: string) => path.replace(/^flows\//, "").replace(/\.ya?ml$/, "");

function slots(wired: Record<string, string>, known: Record<string, Port> | null, more: Port | null): Slot[] {
  const named = Object.entries(known ?? {}).map(([port, spec]) => ({
    ...spec,
    port,
    data: wired[port] ?? "",
    fixed: true,
  }));
  const extra = Object.entries(wired)
    .filter(([port]) => !known || !(port in known))
    .map(([port, data]) => ({ kind: more?.kind ?? null, required: false, port, data, fixed: false }));
  return [...named, ...extra];
}

/**
 * Datasets, transforms and wires of every flow file. A dataset exists as soon as an output names it.
 * A file that cannot be read stands in with its text from `valid`. `functions` are the Python functions of the
 * project, which say what a python transform takes and gives.
 */
export function graphDerive(files: Files, valid: Files = {}, functions: Functions = {}): FlowGraph {
  const graph: FlowGraph = { nodes: [], byName: {}, edges: [], flows: [], notes: [], broken: {} };
  const add = (node: FlowNode) => {
    graph.nodes.push(node);
    graph.byName[node.name] = node;
  };
  const entries: { file: string; name: string; value: Value }[] = [];
  for (const file of Object.keys(files).filter(isFlow).toSorted()) {
    const found = fileParse(files[file] ?? "");
    if (found.error) graph.broken[file] = found.error;
    const { value } = found.error && valid[file] ? fileParse(valid[file]) : found;
    graph.flows.push({ file, description: typeof value.description === "string" ? value.description : "" });
    for (const [name, raw] of Object.entries(isObject(value.transforms) ? value.transforms : {})) {
      if (graph.byName[name]) continue;
      const inner = isObject(raw) ? raw : {};
      const type = textOf(inner.type);
      const signature = signatureOf(type, inner, functions);
      add({
        name,
        role: "transform",
        file,
        type,
        kind: "",
        value: inner,
        declared: true,
        external: false,
        foreign: false,
        typed: false,
        enabled: inner.enabled !== false,
        inputs: slots(names(inner.inputs), signature.inputs, signature.more),
        outputs: slots(
          names(inner.outputs),
          signature.outputs &&
            Object.fromEntries(
              Object.entries(signature.outputs).map(([port, kind]) => [port, { kind, required: true }]),
            ),
          null,
        ),
        more: signature.more,
      });
    }
    for (const [name, raw] of Object.entries(isObject(value.datasets) ? value.datasets : {}))
      entries.push({ file, name, value: isObject(raw) ? raw : {} });
    for (const [name, raw] of Object.entries(isObject(value.notes) ? value.notes : {})) {
      const inner = isObject(raw) ? raw : {};
      const color = NOTE_COLORS.find((item) => item === inner.color) ?? "yellow";
      graph.notes.push({
        id: `note:${file}#${name}`,
        file,
        name,
        text: textOf(inner.text),
        near: textOf(inner.near),
        color,
      });
    }
  }
  const writers = new Map<string, { name: string; port: string; kind: Kind; file: string; type: string }>();
  for (const node of graph.nodes) {
    for (const slot of node.outputs) {
      if (slot.data && !writers.has(slot.data) && !graph.byName[slot.data])
        writers.set(slot.data, {
          name: node.name,
          port: slot.port,
          kind: slot.kind ?? "table",
          file: node.file,
          type: node.type,
        });
    }
  }
  const dataset = (name: string, file: string, value: Value, declared: boolean) => {
    const writer = writers.get(name);
    add({
      name,
      role: "dataset",
      file,
      type: writer?.type ?? "input",
      kind: writer?.kind ?? "table",
      value,
      declared,
      ...(writer ? { writer: { name: writer.name, port: writer.port } } : {}),
      external: (typeof value.connection === "string" && value.connection !== "") || value.dataset !== undefined,
      foreign: value.dataset !== undefined,
      typed: isObject(value.values),
      enabled: true,
      inputs: [],
      outputs: [],
      more: null,
    });
  };
  for (const { file, name, value } of entries) if (!graph.byName[name]) dataset(name, file, value, true);
  for (const [name, writer] of writers) if (!graph.byName[name]) dataset(name, writer.file, {}, false);
  for (const node of graph.nodes) {
    for (const slot of node.inputs)
      if (graph.byName[slot.data]?.role === "dataset")
        graph.edges.push({ source: slot.data, target: node.name, port: slot.port, side: "in" });
    for (const slot of node.outputs)
      if (graph.byName[slot.data]?.writer?.name === node.name && graph.byName[slot.data]?.writer?.port === slot.port)
        graph.edges.push({ source: node.name, target: slot.data, port: slot.port, side: "out" });
  }
  return graph;
}

/** Every node behind the ones that it comes from. */
export function ordered(graph: FlowGraph): FlowNode[] {
  const [result, seen] = [new Set<FlowNode>(), new Set<string>()];
  const visit = (node: FlowNode) => {
    if (seen.has(node.name)) return;
    seen.add(node.name);
    for (const edge of graph.edges) if (edge.target === node.name) visit(graph.byName[edge.source]!);
    result.add(node);
  };
  graph.nodes.forEach(visit);
  return [...result];
}

export function reach(graph: FlowGraph, name: string, side: "upstream" | "downstream"): Set<string> {
  const [from, to] = side === "upstream" ? (["target", "source"] as const) : (["source", "target"] as const);
  const found = new Set<string>();
  const pending = [name];
  while (pending.length) {
    const current = pending.pop();
    for (const edge of graph.edges) {
      if (edge[from] === current && !found.has(edge[to])) {
        found.add(edge[to]);
        pending.push(edge[to]);
      }
    }
  }
  return found;
}

/** The port of a transform that a dataset goes to when it is dropped on the transform, not on a port. */
export function portFor(graph: FlowGraph, data: string, transform: string): string | null {
  const [from, to] = [graph.byName[data], graph.byName[transform]];
  if (!from || !to || from.role !== "dataset" || to.role !== "transform") return null;
  const fits = (slot: Slot) => !slot.kind || slot.kind === from.kind;
  const free = to.inputs.find((slot) => slot.fixed && !slot.data && fits(slot));
  if (free) return free.port;
  if (to.more && (!to.more.kind || to.more.kind === from.kind)) return "+";
  return to.inputs.find((slot) => slot.fixed && fits(slot))?.port ?? null;
}

/** What is added to a table in place has no snapshot that a transform could read. */
export const isReadable = (node: FlowNode) =>
  node.role === "dataset" && node.value.mode !== "append" && node.value.mode !== "merge";

/** Why a wire is refused, or null when it is allowed. `port` is the input it would go to, `+` for a new one. */
export function connectionProblem(
  graph: FlowGraph,
  source: string,
  target: string,
  port?: string | null,
): string | null {
  const [from, to] = [graph.byName[source], graph.byName[target]];
  if (!from || !to) return t`Unknown node`;
  if (source === target) return t`A node cannot read itself`;
  if (from.role === "transform")
    return to.writer
      ? t`${to.name} is written by ${to.writer.name}. A transform names what it writes in its outputs`
      : t`Nothing writes ${to.name}. A transform names what it writes in its outputs`;
  if (to.role === "dataset") return t`A dataset is read by a transform. Add one between the two`;
  if (!isReadable(from)) return t`${from.name} is written with mode ${textOf(from.value.mode)}, so it cannot be read`;
  const wanted = port ?? portFor(graph, source, target);
  if (!wanted) return t`A ${to.type} transform takes no ${word(from.kind)}`;
  const slot = wanted === "+" ? to.more : (to.inputs.find((item) => item.port === wanted) ?? to.more);
  if (!slot) return t`A ${to.type} transform has no input ${wanted}`;
  if (slot.kind && slot.kind !== from.kind)
    return wanted === "+"
      ? t`This input takes a ${word(slot.kind)}, and ${from.name} is a ${word(from.kind)}`
      : t`The input ${wanted} takes a ${word(slot.kind)}, and ${from.name} is a ${word(from.kind)}`;
  if (reach(graph, target, "downstream").has(source)) return t`This would close a cycle`;
  return null;
}
