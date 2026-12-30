/** Canvas and form actions, each as a small edit of the YAML text. Comments and untouched lines survive. */
import { t } from "@lingui/core/macro";
import { type Document, isMap, type Pair, YAMLMap } from "yaml";

import { word } from "@/shared/i18n";

import {
  EMPTY_FLOW,
  fileParse,
  type Files,
  type FlowGraph,
  type FlowNode,
  type FlowNote,
  graphDerive,
  isFlow,
  MANIFEST,
  mentionsOf,
  namingsOf,
  portFor,
  type BuiltIn,
  type TransformType,
  type Value,
} from "./graph";
import { pluginOf } from "./plugins";
import { DATA, isSingle, type Kind, outputsNamed } from "./ports";
import { argumentAdd, codeRead, codeTemplate } from "./python";
import { keyOf, type Path, textEdit, textWrite, valueCreate, valueMerge } from "./yaml";

type Section = "datasets" | "transforms" | "notes";

function change(files: Files, file: string, edit: (document: Document) => void): Files {
  const text = textEdit(files[file] ?? EMPTY_FLOW, edit);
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

const sectionOf = (node: FlowNode): Section => (node.role === "dataset" ? "datasets" : "transforms");
const inputsOf = (node: FlowNode) => (node.value.inputs ?? {}) as Record<string, string>;
const outputsOf = (node: FlowNode) => (node.value.outputs ?? {}) as Record<string, string>;

/** Puts an entry behind the others of its section, with an empty line in front of it. */
function entryPush(document: Document, section: Section, pair: Pair) {
  if (!isMap(document.get(section, true))) {
    const fresh = new YAMLMap();
    // Datasets stand above the transforms that use them.
    if (section === "datasets" && isMap(document.contents)) {
      const at = document.contents.items.findIndex((item) => keyOf(item) === "transforms");
      document.contents.items.splice(
        at < 0 ? document.contents.items.length : at,
        0,
        document.createPair(section, fresh),
      );
    } else document.set(section, fresh);
  }
  const entries = document.get(section, true) as YAMLMap;
  entries.flow = false;
  if (typeof pair.key === "object" && pair.key)
    (pair.key as { spaceBefore?: boolean }).spaceBefore = entries.items.length > 0;
  entries.items.push(pair);
}

function entryAdd(files: Files, file: string, section: Section, name: string, value: Value): Files {
  return change(files, file, (document) => {
    const entry = new YAMLMap();
    for (const [key, inner] of Object.entries(value))
      entry.set(document.createNode(key), valueCreate(document, inner, [key]));
    entryPush(document, section, document.createPair(name, entry));
  });
}

/** Takes the entry of a node away. A dataset without an entry has none, and is gone when nothing writes it. */
function entryDelete(files: Files, node: FlowNode): Files {
  if (!node.declared) return files;
  return change(files, node.file, (document) => {
    document.deleteIn([sectionOf(node), node.name]);
    const left = document.get(sectionOf(node), true);
    if (node.role === "dataset" && isMap(left) && left.items.length === 0) document.delete("datasets");
  });
}

/**
 * Set one field of a dataset or of a transform, or remove it with undefined.
 * A dataset gets its entry with its first setting and loses it with its last one.
 */
export function nodeSet(files: Files, name: string, path: Path, value: unknown): Files {
  const node = graphDerive(files).byName[name];
  if (!node) return files;
  if (node.role === "dataset" && !node.declared) {
    if (value === undefined) return files;
    const [key = "", ...rest] = path;
    const inner = rest.reduceRight<unknown>((result, part) => ({ [part]: result }), value);
    return entryAdd(files, node.file, "datasets", name, { [key]: inner });
  }
  const next = change(files, node.file, (document) => valueSet(document, [sectionOf(node), name, ...path], value));
  const after = graphDerive(next).byName[name];
  const empty = after?.role === "dataset" && after.declared && after.writer && Object.keys(after.value).length === 0;
  return empty && after ? entryDelete(next, after) : next;
}

/**
 * Write the ops of a query transform. An output that an op names gets a dataset, and one that no op names any more
 * loses it. An output that only got another name keeps the dataset it has.
 */
export function opsSet(files: Files, transform: string, ops: Value[]): Files {
  const node = graphDerive(files).byName[transform];
  if (!node) return files;
  const next = nodeSet(files, transform, ["ops"], ops);
  const wired = outputsOf(node);
  const ports = [DATA, ...outputsNamed(ops).map((item) => item.port)];
  const loose = Object.keys(wired).filter((port) => !ports.includes(port));
  const open = ports.filter((port) => !(port in wired));
  if (!loose.length && !open.length) return next;
  const renamed = loose.length === 1 && open.length === 1 ? wired[loose[0] ?? ""] : undefined;
  const stem = inputsOf(node)[DATA] ?? transform;
  const outputs: Record<string, string> = {};
  for (const port of ports)
    outputs[port] =
      wired[port] ??
      renamed ??
      nameFree(port === DATA ? `${stem}_prepared` : `${stem}_${port}`, [...allNames(files), ...Object.values(outputs)]);
  return nodeSet(next, transform, ["outputs"], outputs);
}

/** The ops without the output that one of them names. */
export function outputDrop(ops: Value[], port: string): Value[] {
  const place = outputsNamed(ops).find((item) => item.port === port);
  if (!place) return ops;
  return ops.map((item, index) => {
    if (index !== place.index) return item;
    const { [place.field]: _, ...inner } = item[place.op] as Value;
    return { ...item, [place.op]: place.op === "filter" ? inner.where : inner };
  });
}

export const transformAdd = (files: Files, file: string, name: string, value: Value) =>
  entryAdd(files, file, "transforms", name, value);
export const datasetAdd = (files: Files, file: string, name: string, value: Value) =>
  entryAdd(files, file, "datasets", name, value);

/** What goes with the nodes when they are deleted: a transform takes what it writes, a dataset its transform. */
export function deletionOf(graph: FlowGraph, names: string[]): string[] {
  const gone = new Set<string>();
  for (const name of names) {
    const node = graph.byName[name];
    if (!node) continue;
    gone.add(name);
    if (node.role === "transform") for (const slot of node.outputs) if (slot.data) gone.add(slot.data);
    const writer = node.writer ? graph.byName[node.writer.name] : undefined;
    // A part of a split leaves with its fraction, and rows that an op leaves out with the field that names them.
    // Any other dataset is all that its transform is there for.
    const aside = writer && (writer.type === "query" || isSingle(writer.type)) && node.writer?.port !== DATA;
    const part = writer?.type === "split" || aside;
    if (writer && (!part || writer.outputs.every((slot) => !slot.data || names.includes(slot.data))))
      for (const other of deletionOf(graph, [writer.name])) gone.add(other);
  }
  return [...gone];
}

export function nodesDelete(files: Files, names: string[]): Files {
  const graph = graphDerive(files);
  const gone = new Set(deletionOf(graph, names));
  let result = files;
  for (const name of gone) {
    const node = graphDerive(result).byName[name];
    if (!node) continue;
    const writer = node.writer && !gone.has(node.writer.name) ? graph.byName[node.writer.name] : undefined;
    const port = node.writer?.port ?? "";
    if (writer?.type === "query") {
      const ops = (graphDerive(result).byName[writer.name]?.value.ops ?? []) as Value[];
      result = opsSet(result, writer.name, outputDrop(ops, port));
    } else if (writer && isSingle(writer.type)) {
      const { [port]: _, ...left } = outputsOf(writer);
      result = nodeSet(result, writer.name, ["outputs"], left);
    } else if (writer) {
      const without = <T>(wired: Record<string, T>) =>
        Object.fromEntries(Object.entries(wired).filter(([key]) => key !== port));
      const [outputs, into] = [
        without(outputsOf(writer)),
        without((writer.value.into ?? {}) as Record<string, number>),
      ];
      result = nodeSet(nodeSet(result, writer.name, ["outputs"], outputs), writer.name, ["into"], into);
    }
    result = entryDelete(result, graphDerive(result).byName[name] ?? node);
  }
  // A note stays when what it stood beside is gone. It may still be true.
  return graph.notes
    .filter((note) => gone.has(note.near))
    .reduce((left, note) => noteSet(left, note.id, { near: undefined }), result);
}

/** Change a name and every place that uses it, in every file of the project. */
export function nodeRename(files: Files, from: string, to: string): Files {
  const graph = graphDerive(files);
  const renamed = graph.byName[from];
  if (!renamed) return files;
  let result = files;
  for (const file of Object.keys(files).filter(isFlow)) {
    const places: Path[] = [];
    if (renamed.role === "dataset") {
      for (const node of graph.nodes.filter((item) => item.file === file)) {
        if (node.role === "dataset")
          places.push(
            ...namingsOf(node.value)
              .filter((item) => item.data === from)
              .map((item) => ["datasets", node.name, ...item.path]),
          );
        for (const [side, wired] of [
          ["inputs", inputsOf(node)],
          ["outputs", outputsOf(node)],
        ] as const)
          for (const [port, data] of Object.entries(wired))
            if (data === from) places.push(["transforms", node.name, side, port]);
      }
    }
    for (const note of graph.notes)
      if (note.file === file && note.near === from) places.push(["notes", note.name, "near"]);
    const own = renamed.declared && renamed.file === file;
    if (!places.length && !own) continue;
    result = change(result, file, (document) => {
      for (const path of places) document.setIn(path, to);
      if (!own) return;
      const entries = document.get(sectionOf(renamed), true) as YAMLMap;
      const pair = entries.items.find((item) => keyOf(item) === from);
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

/** Give an input port of a transform another name, and follow it in the ops that read it. */
export function portRename(files: Files, transform: string, from: string, to: string): Files {
  const node = graphDerive(files).byName[transform];
  if (!node || !to || from === to || to in inputsOf(node)) return files;
  const inputs = Object.fromEntries(
    Object.entries(inputsOf(node)).map(([port, data]) => [port === from ? to : port, data]),
  );
  const places = mentionsOf(node.value).filter((item) => item.port === from);
  return change(nodeSet(files, transform, ["inputs"], inputs), node.file, (document) => {
    for (const { path } of places) document.setIn(["transforms", transform, ...path], to);
  });
}

/**
 * Let a transform read a dataset. Without a port, the dataset takes the first free port of its kind,
 * or a new port with its own name where the transform takes more. `+` asks for a new port.
 */
export function edgeAdd(files: Files, data: string, transform: string, port?: string | null): Files {
  const graph = graphDerive(files);
  const target = graph.byName[transform];
  const wanted = port ?? portFor(graph, data, transform);
  if (!target || !wanted) return files;
  const inputs = inputsOf(target);
  if (wanted !== "+") return nodeSet(files, transform, ["inputs"], { ...inputs, [wanted]: data });
  if (Object.values(inputs).includes(data)) return files;
  const added = nameFree(data, [...Object.keys(inputs), ...target.inputs.map((slot) => slot.port)]);
  const wired = nodeSet(files, transform, ["inputs"], { ...inputs, [added]: data });
  const { code } = target.value;
  if (typeof code !== "string") return wired;
  return nodeSet(wired, transform, ["code"], argumentAdd(code, added, graph.byName[data]?.kind || "table"));
}

/**
 * Write the code of a python transform. When one argument or one result got another name, the dataset on it
 * follows: it is the only one without a port, and the port is the only one without a dataset.
 */
export function codeSet(files: Files, transform: string, code: string): Files {
  const node = graphDerive(files).byName[transform];
  if (!node) return files;
  const written = nodeSet(files, transform, ["code"], code);
  const read = codeRead(code);
  if (!read) return written;
  const follow = (result: Files, side: "inputs" | "outputs", wired: Record<string, string>, ports: string[]) => {
    const loose = Object.keys(wired).filter((port) => !ports.includes(port));
    const open = ports.filter((port) => !(port in wired));
    if (loose.length !== 1 || open.length !== 1) return result;
    const renamed = Object.entries(wired).map(([port, data]) => [port === loose[0] ? open[0] : port, data]);
    return nodeSet(result, transform, [side], Object.fromEntries(renamed));
  };
  const inputs = follow(written, "inputs", inputsOf(node), Object.keys(read.inputs));
  return follow(inputs, "outputs", outputsOf(node), Object.keys(read.ports));
}

/** Let a python transform run code of its own, or a function of the project. The other one goes. */
export function codeSwitch(files: Files, transform: string, own: boolean): Files {
  const node = graphDerive(files).byName[transform];
  if (!node) return files;
  const { byName } = graphDerive(files);
  const wired = Object.entries(inputsOf(node)).map(([port, data]) => ({ port, kind: byName[data]?.kind || "table" }));
  const cleared = nodeSet(files, transform, [own ? "function" : "code"], undefined);
  return own
    ? codeSet(cleared, transform, codeTemplate(transform, wired))
    : nodeSet(cleared, transform, ["function"], "");
}

/** Take one input of a transform away. A port that the transform needs stays on the canvas, empty. */
export function edgeDelete(files: Files, transform: string, port: string): Files {
  const node = graphDerive(files).byName[transform];
  if (!node || !(port in inputsOf(node))) return files;
  const { [port]: _, ...rest } = inputsOf(node);
  return nodeSet(files, transform, ["inputs"], rest);
}

export function nameFree(wanted: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  if (!used.has(wanted)) return wanted;
  let number = 2;
  while (used.has(`${wanted}_${number}`)) number += 1;
  return `${wanted}_${number}`;
}

const allNames = (files: Files) => graphDerive(files).nodes.map((node) => node.name);

/** How a new transform and what it writes are called: a verb in front of the input, a word behind it. */
const WORDS: Record<BuiltIn, { verb: string; outputs: Record<string, string> }> = {
  query: { verb: "prepare", outputs: { [DATA]: "prepared" } },
  sql: { verb: "query", outputs: { [DATA]: "queried" } },
  python: { verb: "run", outputs: { [DATA]: "processed" } },
  split: { verb: "split", outputs: { train: "train", test: "test" } },
  train: { verb: "train", outputs: { model: "model" } },
  train_auto: { verb: "train", outputs: { model: "model" } },
  train_python: { verb: "train", outputs: { model: "model" } },
  train_clusters: { verb: "cluster", outputs: { model: "cluster_model" } },
  train_anomalies: { verb: "inspect", outputs: { model: "anomaly_model" } },
  train_forecast: { verb: "learn", outputs: { model: "forecast_model" } },
  predict: { verb: "score", outputs: { [DATA]: "scored" } },
  forecast: { verb: "forecast", outputs: { [DATA]: "forecast" } },
  evaluate: { verb: "evaluate", outputs: { evaluation: "evaluation" } },
  sync: { verb: "copy", outputs: { [DATA]: "copy" } },
  filter: { verb: "filter", outputs: { [DATA]: "filtered" } },
  sort: { verb: "sort", outputs: { [DATA]: "sorted" } },
  top: { verb: "rank", outputs: { [DATA]: "top" } },
  limit: { verb: "limit", outputs: { [DATA]: "limited" } },
  sample: { verb: "sample", outputs: { [DATA]: "sample" } },
  unique: { verb: "deduplicate", outputs: { [DATA]: "distinct" } },
  group_by: { verb: "group", outputs: { [DATA]: "grouped" } },
  window: { verb: "window", outputs: { [DATA]: "windowed" } },
  pivot: { verb: "pivot", outputs: { [DATA]: "pivoted" } },
  unpivot: { verb: "unpivot", outputs: { [DATA]: "unpivoted" } },
  transpose: { verb: "transpose", outputs: { [DATA]: "transposed" } },
  join: { verb: "join", outputs: { [DATA]: "joined" } },
  join_asof: { verb: "align", outputs: { [DATA]: "aligned" } },
  join_fuzzy: { verb: "match", outputs: { [DATA]: "matched" } },
  join_near: { verb: "locate", outputs: { [DATA]: "nearby" } },
  join_area: { verb: "place", outputs: { [DATA]: "placed" } },
  concat: { verb: "append", outputs: { [DATA]: "combined" } },
  compare_rows: { verb: "compare", outputs: { [DATA]: "compared" } },
  resample: { verb: "resample", outputs: { [DATA]: "steps" } },
};

/** The settings a new transform starts with. Empty ones are required and the form points at them. */
function transformTemplate(type: TransformType, name: string, input?: { port: string; kind: Kind }): Value {
  switch (type) {
    case "query":
      return { ops: [] };
    case "sql":
      return { query: `SELECT *\nFROM ${input?.port ?? "t"}\n` };
    case "python":
      return { code: codeTemplate(name, input ? [input] : []) };
    case "split":
      return { into: { train: 0.8, test: 0.2 } };
    case "train":
      return { target: "", estimator: "lightgbm.LGBMClassifier" };
    case "train_auto":
      return { target: "", preset: "quick" };
    case "train_python":
      return { target: "", function: "" };
    case "train_clusters":
      return { algorithm: "kmeans", clusters: [2, 10] };
    case "train_anomalies":
      return { share: 0.01 };
    case "train_forecast":
      return { target: "", time: "", horizon: 7, preset: "quick" };
    case "filter":
      return { where: "" };
    case "sort":
      return { order: [] };
    case "top":
      return { rows: 3, order: [] };
    case "limit":
    case "sample":
      return { rows: 1000 };
    case "group_by":
      return { by: [], agg: { rows: "COUNT(*)" } };
    case "window":
      return { add: { row: { function: "row_number" } } };
    case "pivot":
      return { on: "", index: [], values: "", aggregate: "first" };
    case "unpivot":
      return { on: [], index: [] };
    case "transpose":
      return { names: "" };
    case "join":
      return { on: [], how: "left" };
    case "join_asof":
      return { on: "", strategy: "backward" };
    case "join_fuzzy":
      return { on: "", to: "" };
    case "join_near":
      return { at: ["", ""], to: ["", ""], within: 1 };
    case "join_area":
      return { at: ["", ""], area: "" };
    case "concat":
      return { how: "vertical" };
    case "compare_rows":
      return { keep: "both" };
    case "resample":
      return { column: "", every: "day", values: {} };
    default:
      return { ...pluginOf(type)?.starts };
  }
}

/** How a new transform and what it writes are called. The type of a plugin is its own word. */
function wordsOf(type: TransformType): { verb: string; outputs: Record<string, string> } {
  const known = WORDS[type as BuiltIn] as (typeof WORDS)[BuiltIn] | undefined;
  const ports = Object.keys(pluginOf(type)?.ports.outputs ?? { [DATA]: "table" });
  return (
    known ?? { verb: type, outputs: Object.fromEntries(ports.map((port) => [port, port === DATA ? "result" : port])) }
  );
}

/** The input that a dataset goes to first. */
function portFirst(type: TransformType, source: FlowNode): string | undefined {
  const plugin = pluginOf(type);
  if (!plugin) {
    const open = type === "sql" || type === "python";
    const fits = source.kind === "table" || ["predict", "forecast", "evaluate", "python"].includes(type);
    return fits ? (source.kind === "model" ? "model" : open ? source.name : DATA) : undefined;
  }
  const { inputs, more } = plugin.ports;
  const found = Object.entries(inputs).find(([, port]) => !port.kind || port.kind === source.kind);
  return found?.[0] ?? (more && (!more.kind || more.kind === source.kind) ? source.name : undefined);
}

/**
 * A new transform together with the datasets it writes. `from` is the dataset it reads first,
 * which goes to the port of its kind. Returns the files and the name of the transform.
 */
export function transformCreate(
  files: Files,
  file: string,
  type: TransformType,
  from = "",
): { files: Files; name: string } {
  const graph = graphDerive(files);
  const source = graph.byName[from]?.role === "dataset" ? graph.byName[from] : undefined;
  const taken = allNames(files);
  const words = wordsOf(type);
  const stem = source?.name ?? "";
  const name = nameFree(stem ? `${words.verb}_${stem}` : words.verb, taken);
  const outputs: Record<string, string> = {};
  for (const [port, ending] of Object.entries(words.outputs))
    outputs[port] = nameFree(stem ? `${stem}_${ending}` : ending, [...taken, name, ...Object.values(outputs)]);
  const port = source && portFirst(type, source);
  const inputs = port ? { [port]: source.name } : {};
  const input = port ? { port, kind: source.kind || ("table" as const) } : undefined;
  const value = { type, inputs, outputs, ...transformTemplate(type, name, input) };
  return { files: transformAdd(files, file, name, value), name };
}

/** A new dataset that is read from a connection. Returns the files and its name. */
export function datasetCreate(
  files: Files,
  file: string,
  value: Value = { connection: "project", path: "" },
  wanted = "data",
) {
  const name = nameFree(wanted, allNames(files));
  return { files: datasetAdd(files, file, name, value), name };
}

/** Put a new transform between a dataset and the transform that reads it. */
export function transformInsert(
  files: Files,
  type: TransformType,
  edge: { source: string; target: string; port: string },
) {
  const target = graphDerive(files).byName[edge.target];
  if (!target) return { files, name: "" };
  const created = transformCreate(files, target.file, type, edge.source);
  const written = graphDerive(created.files).byName[created.name]?.outputs.find(
    (slot) => slot.kind !== "model" && slot.data,
  );
  return {
    ...created,
    files: written ? edgeAdd(created.files, written.data, edge.target, edge.port) : created.files,
  };
}

/** The entries of the nodes as YAML. A transform takes the entries of what it writes along. */
export function nodesCopy(files: Files, names: string[]): string {
  const { byName } = graphDerive(files);
  const picked = names.flatMap((name) => (byName[name] ? [byName[name]] : []));
  const transforms = picked.filter((node) => node.role === "transform");
  const written = transforms.flatMap((node) =>
    node.outputs.flatMap((slot) => (byName[slot.data] ? [byName[slot.data] as FlowNode] : [])),
  );
  const data = [...new Set([...picked.filter((node) => node.role === "dataset"), ...written])].filter(
    (node) => node.declared,
  );
  return textWrite({
    ...(data.length ? { datasets: Object.fromEntries(data.map((node) => [node.name, node.value])) } : {}),
    ...(transforms.length ? { transforms: Object.fromEntries(transforms.map((node) => [node.name, node.value])) } : {}),
  });
}

/**
 * Add copied nodes under free names. A pasted transform writes new datasets, because a dataset has one
 * transform that writes it. What the pasted transforms read from each other follows the new names.
 */
export function nodesPaste(files: Files, file: string, text: string): { files: Files; names: string[] } {
  const clip = fileParse(text).value;
  const transforms = (typeof clip.transforms === "object" && clip.transforms ? clip.transforms : {}) as Record<
    string,
    Value
  >;
  const data = (typeof clip.datasets === "object" && clip.datasets ? clip.datasets : {}) as Record<string, Value>;
  const taken = allNames(files);
  const names: Record<string, string> = {};
  const fresh = (name: string) => (names[name] ??= nameFree(name, [...taken, ...Object.values(names)]));
  for (const value of Object.values(transforms))
    for (const output of Object.values((value.outputs ?? {}) as Record<string, string>)) fresh(output);
  const pasted: string[] = [];
  let result = files;
  for (const [name, value] of Object.entries(data)) {
    // A dataset that nothing in the clipboard writes is pasted only when it has rows of its own.
    if (!(name in names) && !value.connection && !value.values && !value.dataset) continue;
    result = datasetAdd(result, file, fresh(name), structuredClone(value));
    if (!Object.values(transforms).some((item) => Object.values((item.outputs ?? {}) as object).includes(name)))
      pasted.push(fresh(name));
  }
  for (const [name, raw] of Object.entries(transforms)) {
    const value = structuredClone(raw);
    const follow = (wired: unknown) =>
      Object.fromEntries(
        Object.entries((wired ?? {}) as Record<string, string>).map(([port, item]) => [port, names[item] ?? item]),
      );
    value.inputs = follow(value.inputs);
    value.outputs = follow(value.outputs);
    const added = nameFree(name, [...taken, ...Object.values(names), ...pasted]);
    result = transformAdd(result, file, added, value);
    pasted.unshift(added);
  }
  return { files: result, names: pasted };
}

/**
 * Adds nodes from a part of a flow file. A node that is there already gets the new definition, in the file that it is
 * in, and what is the same in it keeps its comments. Says in an error what is wrong with the text.
 */
export function nodesSet(files: Files, file: string, text: string): { files: Files; names: string[] } {
  const { value, error } = fileParse(text);
  if (error) throw new Error(t`This is no valid YAML. Line ${error.line}: ${error.message}`);
  const graph = graphDerive(files);
  const names: string[] = [];
  let result = files;
  for (const section of ["datasets", "transforms"] as const) {
    for (const [name, definition] of Object.entries((value[section] ?? {}) as Record<string, Value | null>)) {
      const known = graph.byName[name];
      if (known && sectionOf(known) !== section)
        throw new Error(t`${name} is a ${word(known.role)} already. Names are unique in the project`);
      if (definition !== null && (typeof definition !== "object" || Array.isArray(definition)))
        throw new Error(t`${section}.${name} has to be a mapping`);
      const home = known?.file ?? file;
      if (graph.broken[home]) throw new Error(t`${home} has a syntax error, which somebody has to fix first`);
      result = known?.declared
        ? change(result, home, (document) => valueSet(document, [section, name], definition ?? {}))
        : entryAdd(result, home, section, name, definition ?? {});
      names.push(name);
    }
  }
  const other = Object.keys(value).filter((key) => key !== "datasets" && key !== "transforms");
  if (other.length) throw new Error(t`Only datasets and transforms can be set here, not ${other.join(", ")}`);
  if (!names.length) throw new Error(t`There is no dataset and no transform in this`);
  return { files: result, names };
}

export const nodesGroup = (files: Files, names: string[], group: string | undefined) =>
  names.reduce((result, name) => nodeSet(result, name, ["group"], group), files);

/**
 * Leave transforms out of every build, or take them in again. A dataset stands for the transform that writes it.
 * One that is read has none, so nothing happens to it.
 */
export function nodesEnable(files: Files, names: string[], on: boolean): Files {
  return transformsOf(graphDerive(files), names).reduce(
    (result, name) => nodeSet(result, name, ["enabled"], on ? undefined : false),
    files,
  );
}

/** The transforms among the nodes, and the ones that write the datasets among them. */
export const transformsOf = (graph: FlowGraph, names: string[]): string[] => [
  ...new Set(
    names.flatMap((name) => {
      const node = graph.byName[name];
      return node?.role === "transform" ? [name] : node?.writer ? [node.writer.name] : [];
    }),
  ),
];

/** A note in a flow, beside a node when one is given. Returns the files and the id of the note. */
export function noteAdd(files: Files, file: string, note: { text: string; near?: string | undefined }) {
  const taken = graphDerive(files).notes.flatMap((item) => (item.file === file ? [item.name] : []));
  const name = nameFree("note", taken);
  const value = { text: note.text, ...(note.near ? { near: note.near } : {}) };
  return { files: entryAdd(files, file, "notes", name, value), id: `note:${file}#${name}` };
}

type NoteChange = { [K in "text" | "near" | "color"]?: FlowNote[K] | undefined };

export function noteSet(files: Files, id: string, changes: NoteChange): Files {
  const note = graphDerive(files).notes.find((item) => item.id === id);
  if (!note) return files;
  return change(files, note.file, (document) => {
    for (const [field, value] of Object.entries(changes))
      valueSet(document, ["notes", note.name, field], field === "color" && value === "yellow" ? undefined : value);
  });
}

export function noteDelete(files: Files, id: string): Files {
  const note = graphDerive(files).notes.find((item) => item.id === id);
  if (!note) return files;
  return change(files, note.file, (document) => {
    document.deleteIn(["notes", note.name]);
    const left = document.get("notes", true);
    if (isMap(left) && left.items.length === 0) document.delete("notes");
  });
}

/** Move entries to another flow file. Everything keeps working, because names are unique in the project. */
export function nodesMove(files: Files, names: string[], file: string): Files {
  let result = file in files ? files : { ...files, [file]: EMPTY_FLOW };
  const graph = graphDerive(result);
  // What a transform writes goes where the transform goes.
  const all = [
    ...new Set(names.flatMap((name) => [name, ...(graph.byName[name]?.outputs.map((slot) => slot.data) ?? [])])),
  ];
  for (const name of all) {
    const node = graphDerive(result).byName[name];
    if (!node?.declared || node.file === file) continue;
    const section = sectionOf(node);
    // The entry itself moves, with its comments.
    let moved: Pair | undefined;
    result = change(result, node.file, (document) => {
      const entries = document.get(section, true) as YAMLMap;
      moved = entries.items.find((item) => keyOf(item) === name);
      entries.items = entries.items.filter((item) => item !== moved);
      if (section === "datasets" && entries.items.length === 0) document.delete("datasets");
    });
    result = change(result, file, (document) => moved && entryPush(document, section, moved));
  }
  // A note goes where the node goes that it is about.
  for (const note of graph.notes.filter((item) => item.file !== file && all.includes(item.near))) {
    const { text, near, color } = note;
    const added = noteAdd(noteDelete(result, note.id), file, { text, near });
    result = noteSet(added.files, added.id, { color });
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
