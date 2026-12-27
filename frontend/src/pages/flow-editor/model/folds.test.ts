import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";

import { foldOf, foldsRead, foldsReveal } from "./folds";

const step = (name: string, from: string, to: string) =>
  `  ${name}: {type: sync, inputs: {data: ${from}}, outputs: {data: ${to}}}\n`;
const graph = graphDerive({
  "flows/one.yaml": `datasets:\n  a: {connection: f, path: a}\ntransforms:\n${step("ab", "a", "b")}${step("bc", "b", "c")}`,
  "flows/two.yaml": `transforms:\n${step("cd", "c", "d")}${step("de", "d", "e")}`,
});

test("a fold hides everything on its side, and counts what the page would show", () => {
  const folds = [foldOf("b", "after")];
  expect([...foldsRead(graph, folds, "").hidden].toSorted()).toEqual(["bc", "c", "cd", "d", "de", "e"]);
  expect(foldsRead(graph, folds, "").counts).toEqual({ b: { before: 0, after: 6 } });
  // On the page of the first flow, only the next transform of the second one is to be seen.
  expect(foldsRead(graph, folds, "flows/one.yaml").counts).toEqual({ b: { before: 0, after: 3 } });
});

test("two folds hide what is on either side of a node", () => {
  const { hidden, counts } = foldsRead(
    graph,
    [foldOf("c", "before"), foldOf("c", "after"), foldOf("gone", "after")],
    "",
  );
  expect(hidden.has("c")).toBe(false);
  expect(hidden.size).toBe(8);
  expect(counts).toEqual({ c: { before: 4, after: 4 } });
});

test("a node that is picked elsewhere is brought back", () => {
  const folds = [foldOf("c", "before"), foldOf("c", "after")];
  expect(foldsReveal(graph, folds, "d")).toEqual([foldOf("c", "before")]);
  expect(foldsReveal(graph, folds, "c")).toEqual(folds);
});
