import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, test } from "vitest";

import * as edits from "./edits";
import { connectionProblem, type Files, graphDerive, reach } from "./graph";
import { changedFiles, useFlowDocument } from "./store";

const example = "../examples/churn/";
const read = (path: string) => readFileSync(example + path, "utf8");
let files: Files;

beforeEach(() => {
  files = Object.fromEntries(
    ["datenstrecke.yaml", "flows/features.yaml", "flows/model.yaml"].map((path) => [path, read(path)]),
  );
});

/** Lines that differ, so that a test states the whole diff. */
function diff(before: Files, after: Files) {
  const lines = (all: Files) =>
    Object.entries(all).flatMap(([path, text]) => text.split("\n").map((line) => `${path}|${line}`));
  const count = (list: string[]) =>
    list.reduce((map, line) => map.set(line, (map.get(line) ?? 0) + 1), new Map<string, number>());
  const [old, now] = [count(lines(before)), count(lines(after))];
  const only = (a: Map<string, number>, b: Map<string, number>) =>
    [...a]
      .filter(([line, times]) => times > (b.get(line) ?? 0))
      .map(([line]) => line.split("|").slice(1).join("|").trim())
      .filter(Boolean)
      .toSorted((left, right) => left.localeCompare(right));
  return { removed: only(old, now), added: only(now, old) };
}

test("the graph follows from references", () => {
  const graph = graphDerive(files);
  expect(graph.nodes).toHaveLength(11);
  expect(graph.edges).toContainEqual({ source: "activity", output: "", target: "features", local: "activity" });
  expect(graph.edges).toContainEqual({ source: "split", output: "train", target: "churn_model", local: "input" });
  expect([...reach(graph, "churn_model", "downstream")].toSorted()).toEqual(["evaluation", "scores", "scores_export"]);
});

test("the example is already in the style that the editor writes", () => {
  const touched = edits.nodeSet(files, "features", ["description"], "x");
  expect(diff(files, edits.nodeSet(touched, "features", ["description"], undefined))).toEqual({
    removed: [],
    added: [],
  });
});

describe("edits change only their own lines", () => {
  test("set a field", () => {
    const after = edits.nodeSet(files, "features", ["ops", 1, "with_columns", "spend"], "COALESCE(spend, 1)");
    expect(diff(files, after)).toEqual({
      removed: ["spend: COALESCE(spend, 0)"],
      added: ["spend: COALESCE(spend, 1)"],
    });
  });

  test("a comment behind a value stays", () => {
    const after = edits.manifestSet(files, ["environments", "dev", "params", "train_start"], "2026-02-01");
    expect(after["datenstrecke.yaml"]).toContain("train_start: 2026-02-01 # shorter window while developing");
  });

  test("a new step leaves the other steps as they are written", () => {
    const { ops } = graphDerive(files).byName.features!.value as { ops: unknown[] };
    const after = edits.nodeSet(files, "features", ["ops"], [...ops, { filter: "n_events > 5" }]);
    expect(diff(files, after)).toEqual({ removed: [], added: ["- filter: n_events > 5"] });
  });

  test("steps change places with their style", () => {
    const { ops } = graphDerive(files).byName.features!.value as { ops: unknown[] };
    const after = edits.nodeSet(files, "features", ["ops"], [...ops].toReversed());
    expect(diff(files, after)).toEqual({ removed: [], added: [] });
    expect(graphDerive(after).byName.features!.value.ops).toEqual([...ops].toReversed());
  });

  test("a changed step keeps its other fields", () => {
    const { ops } = graphDerive(files).byName.features!.value as { ops: Record<string, object>[] };
    const after = edits.nodeSet(
      files,
      "features",
      ["ops"],
      [{ join: { ...ops[0]!.join, how: "inner" } }, ...ops.slice(1)],
    );
    expect(diff(files, after).added).toEqual(["- join: {with: activity, on: [customer_id], how: inner}"]);
  });

  test("lines that no edit touches keep their spacing", () => {
    const text = `nodes:\n  a: # first\n    type: query     # wide\n    input:   b\n    ops: [ ]\n\n\n  b:\n    type:  source\n    path: "x.csv"   # quoted\n`;
    const after = edits.nodeSet({ "flows/f.yaml": text }, "a", ["input"], "c")["flows/f.yaml"];
    expect(after).toBe(text.replace("input:   b", "input: c"));
  });

  test("a file with another indentation stays valid", () => {
    const text = "nodes:\n    a:\n        type: query\n        ops:\n            - filter: x > 1   # why\n";
    const after = edits.nodeSet({ "flows/f.yaml": text }, "a", ["ops"], [{ filter: "x > 1" }, { select: ["x"] }]);
    expect(graphDerive(after).byName.a!.value.ops).toEqual([{ filter: "x > 1" }, { select: ["x"] }]);
    expect(after["flows/f.yaml"]).toContain("# why");
  });

  test("a long expression stays on its line", () => {
    const long = Array.from({ length: 30 }, (_, index) => `column_${index}`).join(" + ");
    const after = edits.nodeSet(files, "features", ["ops", 1, "with_columns", "spend"], long);
    expect(diff(files, after).added).toEqual([`spend: ${long}`]);
  });

  test("add a node", () => {
    const { files: after, name } = edits.nodeCreate(files, "flows/model.yaml", "query", "scores");
    expect(name).toBe("query");
    expect(diff(files, after)).toEqual({ removed: [], added: ["input: scores", "ops: []", "query:", "type: query"] });
    expect(after["flows/model.yaml"]).toContain("mode: replace\n\n  query:\n");
  });

  test("delete a node", () => {
    const after = edits.nodesDelete(files, ["churn_by_plan"]);
    expect(diff(files, after).added).toEqual([]);
    expect(graphDerive(after).byName.churn_by_plan).toBeUndefined();
  });

  test("rename a node in every file", () => {
    const after = edits.nodeRename(files, "split", "parts");
    expect(diff(files, after)).toEqual({
      removed: ["input: split.test", "input: split.train", "split:"],
      added: ["input: parts.test", "input: parts.train", "parts:"],
    });
    const joined = edits.nodeRename(files, "activity", "usage");
    expect(joined["flows/features.yaml"]).toContain("join: {with: usage, on: [customer_id], how: left}");
    expect(edits.nodeRename(files, "scores_export", "out")["datenstrecke.yaml"]).toContain("build: [out]");
  });
});

describe("connections", () => {
  test("use the field that fits", () => {
    let after = edits.edgeAdd(files, "activity", "churn_by_plan");
    expect(graphDerive(after).byName.churn_by_plan?.value.inputs).toEqual({ f: "features", activity: "activity" });
    after = edits.edgeAdd(after, "features", "split");
    expect(graphDerive(after).byName.split?.value.input).toBe("features");
    after = edits.edgeDelete(after, "activity", "churn_by_plan", "activity");
    expect(graphDerive(after).byName.churn_by_plan?.value.inputs).toEqual({ f: "features" });
  });

  test("removing the edge of a join removes the join", () => {
    const after = edits.edgeDelete(files, "activity", "features", "activity");
    expect(graphDerive(after).byName.features?.value.ops).toHaveLength(2);
  });

  test("cycles and wrong kinds are refused", () => {
    const graph = graphDerive(files);
    expect(connectionProblem(graph, "scores", "activity")).toBe("This would close a cycle");
    expect(connectionProblem(graph, "churn_model", "split")).toBe("A model cannot be read as a dataset");
    expect(connectionProblem(graph, "features", "customers")).toMatch(/source reads/);
    expect(connectionProblem(graph, "scores_export", "scores")).toMatch(/no output/);
    expect(connectionProblem(graph, "customers", "activity")).toBeNull();
  });

  test("a node can go between two others", () => {
    const { files: after, name } = edits.nodeInsert(files, "query", {
      source: "split",
      output: "train",
      target: "churn_model",
      local: "input",
    });
    const graph = graphDerive(after);
    expect(graph.byName[name]?.value.input).toBe("split.train");
    expect(graph.byName.churn_model?.value.input).toBe(name);
  });
});

test("copied nodes get free names and keep their references to each other", () => {
  const text = edits.nodesCopy(files, ["split", "churn_model"]);
  const { files: after, names } = edits.nodesPaste(files, "flows/model.yaml", text);
  expect(names).toEqual(["split_2", "churn_model_2"]);
  const graph = graphDerive(after);
  expect(graph.byName.churn_model_2?.value.input).toBe("split_2.train");
  expect(graph.byName.split_2?.value.input).toBe("features_binned");
});

test("a node moves to a new file", () => {
  const after = edits.nodesMove(files, ["scores_export"], "flows/out.yaml");
  expect(graphDerive(after).byName.scores_export?.file).toBe("flows/out.yaml");
  expect(graphDerive(after).nodes).toHaveLength(11);
});

test("a moved node takes its comments along", () => {
  const commented = {
    ...files,
    "flows/model.yaml": files["flows/model.yaml"]!.replace("mode: replace", "mode: replace # the whole table"),
  };
  const after = edits.nodesMove(commented, ["scores_export"], "flows/exports.yaml");
  expect(after["flows/exports.yaml"]).toContain("mode: replace # the whole table");
});

test("undo covers everything, and typing is one step", () => {
  const store = useFlowDocument.getState();
  store.open(
    "p@b",
    "c",
    Object.entries(files).map(([path, content]) => ({ path, content, hash: "h" })),
  );
  for (const text of ["a", "ab", "abc"])
    store.edit((now) => edits.nodeSet(now, "features", ["description"], text), "description");
  store.edit((now) => edits.nodesDelete(now, ["churn_by_plan"]));
  expect(useFlowDocument.getState().past).toHaveLength(2);
  store.undo();
  store.undo();
  const { base, files: now } = useFlowDocument.getState();
  expect(changedFiles(base, now)).toEqual([]);
  store.redo();
  expect(graphDerive(useFlowDocument.getState().files).byName.features?.value.description).toBe("abc");
});
