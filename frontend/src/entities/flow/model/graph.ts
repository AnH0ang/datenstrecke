import { parseDocument } from "yaml";
import { textOf } from "@/shared/lib/text";

export type NodeType = "source" | "query" | "sql" | "python" | "split" | "train" | "predict" | "evaluate" | "sink";
export type Kind = "dataset" | "model" | "receipt";
export type Files = Record<string, string>;
export type Value = Record<string, unknown>;

export type FlowNode = {
  name: string;
  file: string;
  type: NodeType;
  kind: Kind;
  value: Value;
  /** Output names. A node with one unnamed output has [""]. */
  outputs: string[];
};

/** One mention of a node inside another one, with the place where it is written. */
export type Mention = { local: string; reference: string; path: (string | number)[] };
export type FlowEdge = { source: string; output: string; target: string; local: string };
export type FlowGraph = {
  nodes: FlowNode[];
  byName: Record<string, FlowNode>;
  edges: FlowEdge[];
  flows: { file: string; description: string }[];
  /** Files whose text is not valid YAML, with the first message. */
  broken: Record<string, { message: string; line: number }>;
};

export const MANIFEST = "datenstrecke.yaml";
export const NODE_TYPES: NodeType[] = [
  "source",
  "query",
  "sql",
  "python",
  "split",
  "train",
  "predict",
  "evaluate",
  "sink",
];

const isObject = (value: unknown): value is Value =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isText = (value: unknown): value is string => typeof value === "string" && value !== "";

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

/** Every reference of a node. Edges are never written down, they follow from these. */
export function mentionsOf(value: Value): Mention[] {
  const found: Mention[] = [];
  const add = (local: string, reference: unknown, path: (string | number)[]) => {
    if (isText(reference)) found.push({ local, reference, path });
  };
  add("model", value.model, ["model"]);
  add("input", value.input, ["input"]);
  if (isObject(value.inputs))
    for (const [local, reference] of Object.entries(value.inputs)) add(local, reference, ["inputs", local]);
  if (isObject(value.validation)) add("validation", value.validation.input, ["validation", "input"]);
  if (Array.isArray(value.ops)) {
    value.ops.forEach((op: unknown, index) => {
      if (!isObject(op)) return;
      for (const key of ["join", "join_asof", "concat"]) {
        const inner = op[key];
        if (!isObject(inner)) continue;
        if (Array.isArray(inner.with))
          inner.with.forEach((item, at) => add(String(item), item, ["ops", index, key, "with", at]));
        else add(String(inner.with), inner.with, ["ops", index, key, "with"]);
      }
    });
  }
  return found;
}

/** Places that name a node without reading its data. A rename follows them as well. */
export function namingsOf(value: Value): Mention[] {
  if (!Array.isArray(value.checks)) return [];
  return value.checks.flatMap((check: unknown, index) => {
    const against = isObject(check) && isObject(check.drift) ? check.drift.against : undefined;
    return isText(against) && against !== "previous"
      ? [{ local: "drift", reference: against, path: ["checks", index, "drift", "against"] }]
      : [];
  });
}

export const kindOf = (type: string): Kind => (type === "train" ? "model" : type === "sink" ? "receipt" : "dataset");

export const isFlow = (path: string) => path.startsWith("flows/") && /\.ya?ml$/.test(path);
export const flowName = (path: string) => path.replace(/^flows\//, "").replace(/\.ya?ml$/, "");

/** Nodes and edges of every flow file. A file that cannot be read stands in with its text from `valid`. */
export function graphDerive(files: Files, valid: Files = {}): FlowGraph {
  const graph: FlowGraph = { nodes: [], byName: {}, edges: [], flows: [], broken: {} };
  for (const file of Object.keys(files).filter(isFlow).toSorted()) {
    const parsed = fileParse(files[file] ?? "");
    if (parsed.error) graph.broken[file] = parsed.error;
    const { value } = parsed.error && valid[file] ? fileParse(valid[file]) : parsed;
    graph.flows.push({ file, description: typeof value.description === "string" ? value.description : "" });
    if (!isObject(value.nodes)) continue;
    for (const [name, raw] of Object.entries(value.nodes)) {
      if (graph.byName[name]) continue;
      const inner = isObject(raw) ? raw : {};
      const type = textOf(inner.type) as NodeType;
      const node: FlowNode = {
        name,
        file,
        type,
        kind: kindOf(type),
        value: inner,
        outputs: type === "split" && isObject(inner.into) ? Object.keys(inner.into) : [""],
      };
      graph.nodes.push(node);
      graph.byName[name] = node;
    }
  }
  for (const node of graph.nodes) {
    for (const { local, reference } of mentionsOf(node.value)) {
      const [source = "", output = ""] = reference.split(".");
      if (graph.byName[source]) graph.edges.push({ source, output, target: node.name, local });
    }
  }
  return graph;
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

/** Why a connection is refused, or null when it is allowed. */
export function connectionProblem(graph: FlowGraph, source: string, target: string): string | null {
  const from = graph.byName[source];
  const to = graph.byName[target];
  if (!from || !to) return "Unknown node";
  if (source === target) return "A node cannot read itself";
  if (from.kind === "receipt") return "A sink has no output to read";
  if (to.type === "source") return "A source reads from a connection, not from a node";
  if (from.kind === "model" && !["predict", "evaluate", "python"].includes(to.type))
    return "A model cannot be read as a dataset";
  if (reach(graph, target, "downstream").has(source)) return "This would close a cycle";
  return null;
}
