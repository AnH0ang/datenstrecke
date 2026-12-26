/** Canvas and form actions, each as a small edit of the YAML text. Comments and untouched lines survive. */
import { type Document, isMap, type Pair, YAMLMap } from "yaml";

import {
  fileParse,
  type Files,
  graphDerive,
  isFlow,
  MANIFEST,
  mentionsOf,
  namingsOf,
  type NodeType,
  type Value,
} from "./graph";
import { keyOf, type Path, textEdit, textWrite, valueCreate, valueMerge } from "./yaml";

function change(files: Files, file: string, edit: (document: Document) => void): Files {
  const text = textEdit(files[file] ?? "nodes: {}\n", edit);
  return text === null ? files : { ...files, [file]: text };
}

/** Writes a value at a path, or deletes it with undefined. Missing mappings on the way are created. */
function valueSet(document: Document, path: Path, value: unknown) {
  if (value === undefined) {
    document.deleteIn(path);
    return;
  }
  for (let depth = 1; depth < path.length; depth += 1) {
    if (!document.getIn(path.slice(0, depth), true)) document.setIn(path.slice(0, depth), new YAMLMap());
  }
  const before = document.getIn(path, true);
  const after = before ? valueMerge(document, before, value, path) : valueCreate(document, value, path);
  if (after !== before) document.setIn(path, after);
}

const fileOf = (files: Files, name: string) => graphDerive(files).byName[name]?.file;

/** Set one field of a node, or remove it with undefined. */
export function nodeSet(files: Files, name: string, path: Path, value: unknown): Files {
  const file = fileOf(files, name);
  return file ? change(files, file, (document) => valueSet(document, ["nodes", name, ...path], value)) : files;
}

/** Puts a node behind the others, with an empty line in front of it. */
function nodePush(document: Document, pair: Pair) {
  if (!isMap(document.get("nodes", true))) document.set("nodes", new YAMLMap());
  const nodes = document.get("nodes", true) as YAMLMap;
  nodes.flow = false;
  if (typeof pair.key === "object" && pair.key)
    (pair.key as { spaceBefore?: boolean }).spaceBefore = nodes.items.length > 0;
  nodes.items.push(pair);
}

export function nodeAdd(files: Files, file: string, name: string, value: Value): Files {
  return change(files, file, (document) => {
    const node = new YAMLMap();
    for (const [key, inner] of Object.entries(value))
      node.set(document.createNode(key), valueCreate(document, inner, [key]));
    nodePush(document, document.createPair(name, node));
  });
}

export function nodesDelete(files: Files, names: string[]): Files {
  let result = files;
  for (const name of names) {
    const file = fileOf(result, name);
    if (file) result = change(result, file, (document) => document.deleteIn(["nodes", name]));
  }
  return result;
}

const renamed = (reference: string, from: string, to: string) =>
  reference === from ? to : reference.startsWith(`${from}.`) ? to + reference.slice(from.length) : reference;

/** Change a name and every reference to it, in every file of the project. */
export function nodeRename(files: Files, from: string, to: string): Files {
  const graph = graphDerive(files);
  let result = files;
  for (const file of Object.keys(files).filter(isFlow)) {
    const touched = graph.nodes.filter((node) => node.file === file);
    const places = touched.flatMap((node) =>
      [...mentionsOf(node.value), ...namingsOf(node.value)]
        .filter(({ reference }) => renamed(reference, from, to) !== reference)
        .map((mention) => ({ node: node.name, ...mention })),
    );
    const own = touched.some((node) => node.name === from);
    if (!places.length && !own) continue;
    result = change(result, file, (document) => {
      for (const { node, path, reference } of places)
        document.setIn(["nodes", node, ...path], renamed(reference, from, to));
      if (!own) return;
      const nodes = document.get("nodes", true) as YAMLMap;
      const pair = nodes.items.find((item) => keyOf(item) === from);
      if (pair && typeof pair.key === "object" && pair.key) (pair.key as { value: unknown }).value = to;
    });
  }
  const triggers = fileParse(files[MANIFEST] ?? "").value.triggers as Record<string, { build?: unknown[] }> | undefined;
  for (const [trigger, { build }] of Object.entries(triggers ?? {})) {
    const index = build?.indexOf(from) ?? -1;
    if (index >= 0)
      result = change(result, MANIFEST, (document) => document.setIn(["triggers", trigger, "build", index], to));
  }
  return result;
}

/** Let `target` read `reference`, in the field that fits the kind of both. */
export function edgeAdd(files: Files, reference: string, target: string): Files {
  const graph = graphDerive(files);
  const [source = ""] = reference.split(".");
  const [from, to] = [graph.byName[source], graph.byName[target]];
  if (!from || !to) return files;
  if (from.kind === "model" && to.type !== "python") return nodeSet(files, target, ["model"], reference);
  if (to.type !== "sql" && to.type !== "python") return nodeSet(files, target, ["input"], reference);
  const inputs = (to.value.inputs ?? {}) as Record<string, string>;
  if (Object.values(inputs).includes(reference)) return files;
  const local = nameFree(reference.replace(".", "_"), Object.keys(inputs));
  return nodeSet(files, target, ["inputs"], { ...inputs, [local]: reference });
}

/** Take one input away. A required field stays, empty, so that the form asks for it. */
export function edgeDelete(files: Files, source: string, target: string, local: string): Files {
  const node = graphDerive(files).byName[target];
  if (!node) return files;
  const mention = mentionsOf(node.value).find(
    (item) => item.local === local && item.reference.split(".")[0] === source,
  );
  if (!mention) return files;
  if (mention.path[0] === "ops") return nodeSet(files, target, mention.path.slice(0, 2), undefined);
  if (mention.path[0] === "inputs") {
    const { [local]: _, ...rest } = node.value.inputs as Record<string, string>;
    return nodeSet(files, target, ["inputs"], rest);
  }
  return nodeSet(files, target, mention.path, "");
}

export function nameFree(wanted: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  if (!used.has(wanted)) return wanted;
  let number = 2;
  while (used.has(`${wanted}_${number}`)) number += 1;
  return `${wanted}_${number}`;
}

const allNames = (files: Files) => graphDerive(files).nodes.map((node) => node.name);

/** The fields a new node starts with. Empty ones are required and the form points at them. */
export function nodeTemplate(type: NodeType, reference = ""): Value {
  const input = { input: reference };
  const inputs = reference ? { inputs: { [reference.replace(".", "_")]: reference } } : { inputs: {} };
  const local = reference.replace(".", "_") || "t";
  switch (type) {
    case "source":
      return { type, connection: "project", path: "" };
    case "query":
      return { type, ...input, ops: [] };
    case "sql":
      return { type, ...inputs, query: `SELECT *\nFROM ${local}\n` };
    case "python":
      return { type, function: "", ...inputs };
    case "split":
      return { type, ...input, into: { train: 0.8, test: 0.2 } };
    case "train":
      return { type, ...input, target: "", estimator: "lightgbm.LGBMClassifier", validation: { holdout: 0.2 } };
    case "predict":
    case "evaluate":
      return { type, model: "", ...input };
    case "sink":
      return { type, ...input, connection: "", path: "" };
  }
}

const NAMES: Record<NodeType, string> = {
  source: "source",
  query: "query",
  sql: "sql",
  python: "step",
  split: "split",
  train: "model",
  predict: "scores",
  evaluate: "evaluation",
  sink: "export",
};

/** A new node, connected to `reference` where one is given. Returns the files and the name. */
export function nodeCreate(files: Files, file: string, type: NodeType, reference = ""): { files: Files; name: string } {
  const name = nameFree(NAMES[type], allNames(files));
  const source = reference ? graphDerive(files).byName[reference.split(".")[0] ?? ""] : undefined;
  const value = nodeTemplate(type, source?.kind === "model" ? "" : reference);
  if (source?.kind === "model" && "model" in value) value.model = reference;
  return { files: nodeAdd(files, file, name, value), name };
}

/** Put a new node between two connected ones. */
export function nodeInsert(
  files: Files,
  type: NodeType,
  edge: { source: string; output: string; target: string; local: string },
) {
  const reference = edge.output ? `${edge.source}.${edge.output}` : edge.source;
  const target = graphDerive(files).byName[edge.target];
  if (!target) return { files, name: "" };
  const created = nodeCreate(files, target.file, type, reference);
  const mention = mentionsOf(target.value).find((item) => item.local === edge.local && item.reference === reference);
  return {
    ...created,
    files: mention ? nodeSet(created.files, edge.target, mention.path, created.name) : created.files,
  };
}

export function nodesCopy(files: Files, names: string[]): string {
  const { byName } = graphDerive(files);
  const picked = Object.fromEntries(names.flatMap((name) => (byName[name] ? [[name, byName[name].value]] : [])));
  return textWrite({ nodes: picked });
}

/** Add copied nodes under free names. References among the copied nodes follow the new names. */
export function nodesPaste(files: Files, file: string, text: string): { files: Files; names: string[] } {
  const nodes = fileParse(text).value.nodes;
  if (typeof nodes !== "object" || nodes === null) return { files, names: [] };
  const taken = allNames(files);
  const names: Record<string, string> = {};
  for (const name of Object.keys(nodes)) names[name] = nameFree(name, [...taken, ...Object.values(names)]);
  let result = files;
  for (const [name, raw] of Object.entries(nodes as Record<string, Value>)) {
    const value = structuredClone(raw);
    for (const { path, reference } of mentionsOf(value)) {
      const [head = "", ...rest] = reference.split(".");
      const to = names[head];
      if (!to) continue;
      const holder = path
        .slice(0, -1)
        .reduce<unknown>((at, key) => (at as Record<string | number, unknown>)[key], value);
      (holder as Record<string | number, unknown>)[path.at(-1) as string | number] = [to, ...rest].join(".");
    }
    result = nodeAdd(result, file, names[name] ?? name, value);
  }
  return { files: result, names: Object.values(names) };
}

export const nodesGroup = (files: Files, names: string[], group: string | undefined) =>
  names.reduce((result, name) => nodeSet(result, name, ["group"], group), files);

/** Move nodes to another flow file. References keep working, because names are unique in the project. */
export function nodesMove(files: Files, names: string[], file: string): Files {
  let result = file in files ? files : { ...files, [file]: "nodes: {}\n" };
  for (const name of names) {
    const node = graphDerive(result).byName[name];
    if (!node || node.file === file) continue;
    // The node itself moves, with its comments.
    let moved: Pair | undefined;
    result = change(result, node.file, (document) => {
      const nodes = document.get("nodes", true) as YAMLMap;
      moved = nodes.items.find((item) => keyOf(item) === name);
      nodes.items = nodes.items.filter((item) => item !== moved);
    });
    result = change(result, file, (document) => moved && nodePush(document, moved));
  }
  return result;
}

/** Any field of the manifest. */
export const manifestSet = (files: Files, path: Path, value: unknown): Files =>
  change(files, MANIFEST, (document) => valueSet(document, path, value));

export const flowDescribe = (files: Files, file: string, description: string) =>
  change(files, file, (document) => {
    if (description) document.set("description", description);
    else document.delete("description");
  });
