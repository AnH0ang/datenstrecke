/** Steps of a query transform on the clipboard: a part of its YAML, so they can also be pasted into the file. */
import { textOf } from "@/shared/lib/text";

import { edgeAdd, nameFree, nodeSet, outputDrop } from "./edits";
import { fileParse, type Files, graphDerive, mentionsOf, type Value } from "./graph";
import { DATA, outputsNamed } from "./ports";
import { textWrite } from "./yaml";

const isObject = (value: unknown): value is Value =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const inputsOf = (files: Files, name: string) =>
  (graphDerive(files).byName[name]?.value.inputs ?? {}) as Record<string, string>;

/** Copies of steps write no outputs of their own, because each output is written once. */
export const stepsAlone = (ops: Value[]): Value[] =>
  outputsNamed(ops).reduce((left, { port }) => outputDrop(left, port), ops);

/** The steps as YAML, with the inputs that their joins read. */
export function stepsCopy(ops: Value[], inputs: Record<string, string>): string {
  const read = mentionsOf({ ops }).filter(({ port }) => inputs[port]);
  return textWrite({
    ...(read.length ? { inputs: Object.fromEntries(read.map(({ port }) => [port, inputs[port]])) } : {}),
    ops,
  });
}

/**
 * Put copied steps into a transform, in front of the step `at`. A dataset that a pasted join reads becomes an input,
 * or is read through the input that it already is. Without steps in the text, nothing changes.
 */
export function stepsPaste(files: Files, name: string, at: number, text: string): { files: Files; count: number } {
  const found = fileParse(text).value as unknown;
  const clip = Array.isArray(found) ? { ops: found as unknown[] } : isObject(found) ? found : {};
  const node = graphDerive(files).byName[name];
  if (node?.type !== "query" || !Array.isArray(clip.ops) || !clip.ops.length || !clip.ops.every(isObject))
    return { files, count: 0 };
  const ops = stepsAlone(structuredClone(clip.ops));
  const wired = isObject(clip.inputs) ? clip.inputs : {};
  let result = files;
  for (const { port, path } of mentionsOf({ ops })) {
    const data = textOf(wired[port]);
    if (graphDerive(result).byName[data]?.role !== "dataset") continue;
    const reads = (own: string) => own !== DATA && inputsOf(result, name)[own] === data;
    const inputs = inputsOf(result, name);
    const own = Object.keys(inputs).find(reads) ?? nameFree(port, [DATA, ...Object.keys(inputs)]);
    if (!inputs[own]) result = edgeAdd(result, data, name, own);
    // The path starts at the transform. The last part names the port in a mapping or in a list.
    const place = path.slice(1, -1).reduce<unknown>((value, part) => (value as Value)[part], ops) as Value;
    place[String(path.at(-1))] = own;
  }
  const before = (Array.isArray(node.value.ops) ? node.value.ops : []) as Value[];
  const next = [...before.slice(0, at), ...ops, ...before.slice(at)];
  return { files: nodeSet(result, name, ["ops"], next), count: ops.length };
}
