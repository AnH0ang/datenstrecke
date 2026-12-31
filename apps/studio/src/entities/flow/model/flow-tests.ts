/** The tests of the flows, as `tests/*.yaml` holds them. */
import { isMap, parseDocument } from "yaml";

import type { FlowNode } from "./graph";
import { isLazy } from "./ports";
import { textEdit } from "./yaml";

/** One entry. Its fixtures are paths below `tests/`, by the port that they stand for. */
export type FlowTest = {
  name: string;
  transform: string;
  inputs: Record<string, string>;
  expect: Record<string, string>;
};

/** Whether a flow test can run a transform. It needs one that works on rows alone. */
export const isTestable = ({ role, type, inputs }: FlowNode) =>
  role === "transform" && isLazy(type) && inputs.every((slot) => slot.kind !== "model");

export const isFlowTests = (path: string) => path.startsWith("tests/") && path.endsWith(".yaml");

/** The tests of a file. One that is no valid YAML has none. */
export function flowTestsRead(text: string): FlowTest[] {
  const document = parseDocument(text, { version: "1.2" });
  if (document.errors.length) return [];
  return Object.entries((document.toJS() ?? {}) as Record<string, Partial<FlowTest> | null>).map(([name, entry]) => ({
    name,
    transform: entry?.transform ?? "",
    inputs: entry?.inputs ?? {},
    expect: entry?.expect ?? {},
  }));
}

/** The file with more tests at its end, each with a remark on what it is for. Null when it is no valid YAML. */
export function flowTestsAdd(text: string, tests: (FlowTest & { about: string })[]): string | null {
  return textEdit(text, (document) => {
    if (!isMap(document.contents)) document.contents = document.createNode({}) as never;
    const { contents } = document;
    if (!isMap(contents)) return;
    // A new file is an empty mapping on one line.
    contents.flow = false;
    for (const { name, about, ...test } of tests) {
      const pair = document.createPair(name, test);
      if (isMap(pair.value)) for (const { value } of pair.value.items) if (isMap(value)) value.flow = true;
      const key = document.createNode(name);
      key.commentBefore = ` ${about.replaceAll(/\s+/g, " ")}`;
      key.spaceBefore = contents.items.length > 0;
      pair.key = key as never;
      contents.add(pair as never);
    }
  });
}
