import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, test } from "vitest";

import * as edits from "./edits";
import { connectionProblem, type Files, graphDerive, portFor, reach } from "./graph";
import { changedFiles, useFlowDocument } from "./store";

const example = "../../examples/churn/";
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

describe("nodes from a part of a flow file", () => {
  const recent = `
datasets:
  recent: {checks: [{unique: [customer_id]}]}
transforms:
  sum_recent:
    type: group_by
    inputs: {data: events}
    outputs: {data: recent}
    by: [customer_id]
    agg: {spend: SUM(amount)}
`;

  test("a rename follows a deprecated dataset that names it as its replacement", () => {
    const flow = "datasets:\n  old: {trust: deprecated, instead: orders}\n  orders: {}\n";
    const renamed = edits.nodeRename({ "flows/main.yaml": flow }, "orders", "sales");
    expect(renamed["flows/main.yaml"]).toContain("instead: sales");
  });

  test("new ones go into the file, and nothing else changes", () => {
    const after = edits.nodesSet(files, "flows/features.yaml", recent);
    expect(after.names).toEqual(["recent", "sum_recent"]);
    expect(graphDerive(after.files).byName.recent?.writer?.name).toBe("sum_recent");
    expect(diff(files, after.files).removed).toEqual([]);
  });

  test("a known one gets its new definition where it is", () => {
    const after = edits.nodesSet(
      files,
      "flows/features.yaml",
      "transforms:\n  split_customers: {type: split, inputs: {data: features_binned}, outputs: {train: churn_train}}",
    );
    expect(after.files["flows/features.yaml"]).toBe(files["flows/features.yaml"]);
    expect(Object.keys(graphDerive(after.files).byName.split_customers?.value ?? {})).toEqual([
      "type",
      "inputs",
      "outputs",
    ]);
  });

  test("what is wrong with the text is said", () => {
    const set = (text: string) => () => edits.nodesSet(files, "flows/features.yaml", text);
    expect(set("transforms: {a: [}")).toThrow("no valid YAML. Line 1");
    expect(set("transforms: {events: {type: sql}}")).toThrow("events is a dataset already");
    expect(set("transforms: {a: sort}")).toThrow("transforms.a has to be a mapping");
    expect(set("notes: {a: {text: x}}")).toThrow("not notes");
    expect(set("{}")).toThrow("no dataset and no transform");
  });
});

test("the graph follows from inputs and outputs", () => {
  const graph = graphDerive(files);
  const of = (role: string) => graph.nodes.filter((node) => node.role === role).map((node) => node.name);
  expect(of("transform")).toHaveLength(8);
  expect(of("dataset").toSorted()).toEqual([
    "activity",
    "churn_by_plan",
    "churn_model",
    "churn_scores",
    "churn_test",
    "churn_train",
    "customers",
    "evaluation",
    "events",
    "features",
    "features_binned",
  ]);
  expect(graph.edges).toContainEqual({ source: "activity", target: "join_features", port: "activity", side: "in" });
  expect(graph.edges).toContainEqual({ source: "split_customers", target: "churn_train", port: "train", side: "out" });
  expect(graph.edges).toContainEqual({ source: "churn_model", target: "score_customers", port: "model", side: "in" });
  expect([...reach(graph, "churn_model", "downstream")].toSorted()).toEqual([
    "churn_scores",
    "evaluate_churn",
    "evaluation",
    "score_customers",
  ]);
});

test("a dataset exists once an output names it, and knows what writes it", () => {
  const { byName } = graphDerive(files);
  expect(byName.churn_train).toMatchObject({ role: "dataset", kind: "table", declared: false, type: "split" });
  expect(byName.churn_train?.writer).toEqual({ name: "split_customers", port: "train" });
  expect(byName.churn_model).toMatchObject({ kind: "model", file: "flows/model.yaml" });
  expect(byName.evaluation).toMatchObject({ kind: "evaluation", declared: true });
  expect(byName.customers).toMatchObject({ type: "input", external: true });
  expect(byName.customers?.writer).toBeUndefined();
  expect(byName.churn_scores).toMatchObject({ external: true, type: "predict" });
});

test("a transform lists its ports, wired or not", () => {
  const { byName } = graphDerive(files);
  const ports = (name: string, side: "inputs" | "outputs") =>
    byName[name]![side].map((slot) => [slot.port, slot.kind, slot.data]);
  expect(ports("score_customers", "inputs")).toEqual([
    ["model", "model", "churn_model"],
    ["data", "table", "features_binned"],
  ]);
  expect(ports("train_churn", "inputs")).toEqual([
    ["data", "table", "churn_train"],
    ["validation", "table", ""],
  ]);
  expect(ports("join_features", "inputs").map(([port]) => port)).toEqual(["data", "activity"]);
  expect(byName.join_features?.more).toEqual({ kind: "table", required: false });
  expect(ports("split_customers", "outputs")).toEqual([
    ["train", "table", "churn_train"],
    ["test", "table", "churn_test"],
  ]);
});

test("every way of training has the same ports", () => {
  for (const type of ["train_auto", "train_python"] as const) {
    const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", type, "churn_train");
    const node = graphDerive(after).byName[name]!;
    expect(node.inputs.map((slot) => [slot.port, slot.data])).toEqual([
      ["data", "churn_train"],
      ["validation", ""],
    ]);
    expect(node.outputs.map((slot) => [slot.port, slot.kind])).toEqual([["model", "model"]]);
  }
});

test("a model without a target is trained from one table, and takes nothing to be measured on", () => {
  for (const type of ["train_clusters", "train_anomalies"] as const) {
    const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", type, "features");
    const node = graphDerive(after).byName[name]!;
    expect(node.inputs.map((slot) => [slot.port, slot.data])).toEqual([["data", "features"]]);
    expect(node.outputs.map((slot) => [slot.port, slot.kind])).toEqual([["model", "model"]]);
  }
});

test("the names of clusters stand behind their numbers, which need no quotes", () => {
  const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", "train_clusters", "features");
  const named = edits.nodeSet(after, name, ["names"], { "2": "Savers" });
  expect(diff(after, named).added).toEqual(["2: Savers", "names:"]);
  const more = edits.nodeSet(named, name, ["names"], { "1": "Spenders", "2": "Savers" });
  expect(diff(named, more)).toEqual({ removed: [], added: ["1: Spenders"] });
  expect(graphDerive(more).byName[name]?.value.names).toEqual({ "1": "Spenders", "2": "Savers" });
});

test("a python transform takes and gives what its function says", () => {
  const functions = {
    "steps.features:bin_recency": { inputs: { features: "lazy", old: "model" }, ports: { model: "model" } },
  };
  const node = graphDerive(files, {}, functions).byName.bin_recency!;
  expect(node.inputs.map((slot) => [slot.port, slot.kind, slot.required, slot.data])).toEqual([
    ["features", "table", true, "features"],
    ["old", "model", true, ""],
  ]);
  expect(node.outputs.map((slot) => slot.port)).toEqual(["model", "data"]);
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
    const after = edits.nodeSet(files, "join_features", ["ops", 1, "with_columns", "spend"], "COALESCE(spend, 1)");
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
    const { ops } = graphDerive(files).byName.join_features!.value as { ops: unknown[] };
    const after = edits.nodeSet(files, "join_features", ["ops"], [...ops, { filter: "n_events > 5" }]);
    expect(diff(files, after)).toEqual({ removed: [], added: ["- filter: n_events > 5"] });
  });

  test("steps change places with their style", () => {
    const { ops } = graphDerive(files).byName.join_features!.value as { ops: unknown[] };
    const after = edits.nodeSet(files, "join_features", ["ops"], [...ops].toReversed());
    expect(diff(files, after)).toEqual({ removed: [], added: [] });
    expect(graphDerive(after).byName.join_features!.value.ops).toEqual([...ops].toReversed());
  });

  test("a changed step keeps its other fields", () => {
    const { ops } = graphDerive(files).byName.join_features!.value as { ops: Record<string, object>[] };
    const after = edits.nodeSet(
      files,
      "join_features",
      ["ops"],
      [{ join: { ...ops[0]!.join, how: "inner" } }, ...ops.slice(1)],
    );
    expect(diff(files, after).added).toEqual(["- join: {with: activity, on: [customer_id], how: inner}"]);
  });

  test("lines that no edit touches keep their spacing", () => {
    const text = `transforms:\n  a: # first\n    type: sync     # wide\n    inputs:   {data: b}\n    outputs: { data: c }\n\n\ndatasets:\n  b:\n    connection:  files\n    path: "x.csv"   # quoted\n`;
    const after = edits.nodeSet({ "flows/f.yaml": text }, "a", ["inputs", "data"], "d")["flows/f.yaml"];
    expect(after).toBe(text.replace("inputs:   {data: b}", "inputs: {data: d}"));
  });

  test("a file with another indentation stays valid", () => {
    const text = "transforms:\n    a:\n        type: query\n        ops:\n            - filter: x > 1   # why\n";
    const after = edits.nodeSet({ "flows/f.yaml": text }, "a", ["ops"], [{ filter: "x > 1" }, { select: ["x"] }]);
    expect(graphDerive(after).byName.a!.value.ops).toEqual([{ filter: "x > 1" }, { select: ["x"] }]);
    expect(after["flows/f.yaml"]).toContain("# why");
  });

  test("a long expression stays on its line", () => {
    const long = Array.from({ length: 30 }, (_, index) => `column_${index}`).join(" + ");
    const after = edits.nodeSet(files, "join_features", ["ops", 1, "with_columns", "spend"], long);
    expect(diff(files, after).added).toEqual([`spend: ${long}`]);
  });

  test("a dataset gets its entry with its first setting and loses it with its last", () => {
    const described = edits.nodeSet(files, "churn_train", ["description"], "Four fifths");
    expect(diff(files, described)).toEqual({ removed: [], added: ["churn_train:", "description: Four fifths"] });
    expect(described["flows/model.yaml"]).toContain("path: ml/churn_scores.parquet\n\n  churn_train:\n    description");
    expect(diff(files, edits.nodeSet(described, "churn_train", ["description"], undefined))).toEqual({
      removed: [],
      added: [],
    });
    // One that is read from a connection keeps its entry, which says where it lives.
    expect(graphDerive(edits.nodeSet(files, "customers", ["description"], undefined)).byName.customers?.declared).toBe(
      true,
    );
  });

  test("a new transform comes with what it writes", () => {
    const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", "query", "churn_scores");
    expect(name).toBe("prepare_churn_scores");
    expect(diff(files, after)).toEqual({
      removed: [],
      added: [
        "inputs: {data: churn_scores}",
        "ops: []",
        "outputs: {data: churn_scores_prepared}",
        "prepare_churn_scores:",
        "type: query",
      ],
    });
    expect(after["flows/model.yaml"]).toContain("outputs: {data: churn_scores}\n\n  prepare_churn_scores:\n");
    expect(graphDerive(after).byName.churn_scores_prepared).toMatchObject({ role: "dataset", kind: "table" });
  });

  test("a new transform takes a model on the port for models", () => {
    const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", "predict", "churn_model");
    expect(graphDerive(after).byName[name]?.value).toMatchObject({
      inputs: { model: "churn_model" },
      outputs: { data: "churn_model_scored" },
    });
    // Everything that can read a model gets the wire there.
    for (const type of ["forecast", "evaluate"] as const) {
      const created = edits.transformCreate(files, "flows/model.yaml", type, "churn_model");
      expect(graphDerive(created.files).byName[created.name]?.value.inputs).toEqual({ model: "churn_model" });
    }
    const split = edits.transformCreate(files, "flows/model.yaml", "split", "features");
    expect(graphDerive(split.files).byName[split.name]?.value.outputs).toEqual({
      train: "features_train",
      test: "features_test",
    });
  });

  test("a transform that trains with Python code has the ports of a train transform", () => {
    const { files: after, name } = edits.transformCreate(files, "flows/model.yaml", "train_python", "churn_train");
    const node = graphDerive(after).byName[name];
    expect(node?.value).toEqual({
      type: "train_python",
      inputs: { data: "churn_train" },
      outputs: { model: "churn_train_model" },
      target: "",
      function: "",
    });
    expect(node?.inputs.map((slot) => [slot.port, slot.required])).toEqual([
      ["data", true],
      ["validation", false],
    ]);
    expect(graphDerive(after).byName.churn_train_model?.kind).toBe("model");
  });

  test("a dataset that is read from a connection is added above the transforms", () => {
    const text = "transforms:\n  a: {type: sync, inputs: {}, outputs: {data: c}}\n";
    const { files: after, name } = edits.datasetCreate({ "flows/f.yaml": text }, "flows/f.yaml");
    expect(name).toBe("data");
    expect(after["flows/f.yaml"]).toBe(`datasets:\n  data:\n    connection: project\n    path: ""\n${text}`);
  });

  test("a transform is deleted with what it writes, and a dataset with its transform", () => {
    const after = edits.nodesDelete(files, ["rate_by_plan"]);
    expect(diff(files, after).added).toEqual([]);
    expect(graphDerive(after).byName.churn_by_plan).toBeUndefined();
    const graph = graphDerive(files);
    expect(edits.deletionOf(graph, ["evaluation"]).toSorted()).toEqual(["evaluate_churn", "evaluation"]);
    const gone = graphDerive(edits.nodesDelete(files, ["evaluation"]));
    expect([gone.byName.evaluation, gone.byName.evaluate_churn]).toEqual([undefined, undefined]);
    expect(edits.nodesDelete(files, ["evaluation"])["flows/model.yaml"]).not.toContain("roc_auc");
  });

  test("a part of a split leaves with its fraction", () => {
    const graph = graphDerive(files);
    expect(edits.deletionOf(graph, ["churn_test"])).toEqual(["churn_test"]);
    const split = graphDerive(edits.nodesDelete(files, ["churn_test"])).byName.split_customers;
    expect(split?.value).toMatchObject({ outputs: { train: "churn_train" }, into: { train: 0.8 } });
    expect(edits.deletionOf(graph, ["churn_test", "churn_train"]).toSorted()).toEqual([
      "churn_test",
      "churn_train",
      "split_customers",
    ]);
  });

  test("rename a dataset in every file", () => {
    const after = edits.nodeRename(files, "features_binned", "binned");
    expect(diff(files, after)).toEqual({
      removed: [
        "inputs: {data: features_binned}",
        "inputs: {model: churn_model, data: features_binned}",
        "outputs: {data: features_binned}",
      ],
      added: ["inputs: {data: binned}", "inputs: {model: churn_model, data: binned}", "outputs: {data: binned}"],
    });
    // A join reads a port, not a dataset, so it keeps its name.
    const joined = edits.nodeRename(files, "activity", "usage");
    expect(joined["flows/features.yaml"]).toContain("inputs: {data: customers, activity: usage}");
    expect(joined["flows/features.yaml"]).toContain("join: {with: activity, on: [customer_id], how: left}");
    expect(joined["flows/features.yaml"]).toContain("  usage:\n    description: Activity per customer");
    expect(edits.nodeRename(files, "churn_scores", "out")["datenstrecke.yaml"]).toContain("build: [out]");
    expect(graphDerive(edits.nodeRename(files, "train_churn", "fit")).byName.churn_model?.writer?.name).toBe("fit");
  });

  test("rename a dataset that a check compares with", () => {
    const check = { exists_in: { dataset: "customers", columns: { customer_id: "customer_id" } } };
    const checked = edits.nodeSet(files, "features", ["checks"], [check]);
    const after = graphDerive(edits.nodeRename(checked, "customers", "people")).byName.features?.value.checks;
    expect(after).toEqual([{ exists_in: { ...check.exists_in, dataset: "people" } }]);
  });

  test("rename a port and the joins that read it", () => {
    const after = edits.portRename(files, "join_features", "activity", "usage");
    expect(diff(files, after)).toEqual({
      removed: [
        "- join: {with: activity, on: [customer_id], how: left}",
        "inputs: {data: customers, activity: activity}",
      ],
      added: ["- join: {with: usage, on: [customer_id], how: left}", "inputs: {data: customers, usage: activity}"],
    });
  });
});

describe("wires", () => {
  test("a dataset goes to the port that fits", () => {
    const graph = graphDerive(files);
    expect(portFor(graph, "churn_model", "evaluate_churn")).toBe("model");
    expect(portFor(graph, "churn_test", "train_churn")).toBe("validation");
    expect(portFor(graph, "activity", "rate_by_plan")).toBe("+");
    expect(portFor(graph, "churn_model", "join_features")).toBeNull();
    let after = edits.edgeAdd(files, "activity", "rate_by_plan");
    expect(graphDerive(after).byName.rate_by_plan?.value.inputs).toEqual({ f: "features", activity: "activity" });
    after = edits.edgeAdd(after, "features", "split_customers", "data");
    expect(graphDerive(after).byName.split_customers?.value.inputs).toEqual({ data: "features" });
    after = edits.edgeDelete(after, "rate_by_plan", "activity");
    expect(graphDerive(after).byName.rate_by_plan?.value.inputs).toEqual({ f: "features" });
  });

  test("a port that a transform needs stays, empty", () => {
    const node = graphDerive(edits.edgeDelete(files, "score_customers", "model")).byName.score_customers!;
    expect(node.inputs.map((slot) => [slot.port, slot.data, slot.required])).toEqual([
      ["model", "", true],
      ["data", "features_binned", true],
    ]);
  });

  test("cycles and wrong kinds are refused", () => {
    const graph = graphDerive(files);
    expect(connectionProblem(graph, "churn_scores", "summarize_activity")).toBe("This would close a cycle");
    expect(connectionProblem(graph, "churn_model", "split_customers")).toBe("A split transform takes no model");
    expect(connectionProblem(graph, "features", "score_customers", "model")).toBe(
      "The input model takes a model, and features is a table",
    );
    expect(connectionProblem(graph, "features", "customers")).toMatch(/read by a transform/);
    expect(connectionProblem(graph, "join_features", "churn_by_plan")).toMatch(/outputs/);
    expect(connectionProblem(graph, "customers", "summarize_activity")).toBeNull();
    expect(connectionProblem(graph, "churn_model", "evaluate_churn", "model")).toBeNull();
  });

  test("a transform can go before an input", () => {
    const { files: after, name } = edits.transformInsert(files, "query", {
      source: "churn_train",
      target: "train_churn",
      port: "data",
    });
    const graph = graphDerive(after);
    expect(graph.byName[name]?.value).toMatchObject({
      inputs: { data: "churn_train" },
      outputs: { data: "churn_train_prepared" },
    });
    expect(graph.byName.train_churn?.value.inputs).toEqual({ data: "churn_train_prepared" });
  });
});

test("a pasted transform writes new datasets and reads what was copied with it", () => {
  const text = edits.nodesCopy(files, ["split_customers", "train_churn", "evaluation"]);
  const { files: after, names } = edits.nodesPaste(files, "flows/model.yaml", text);
  expect(names.toSorted()).toEqual(["split_customers_2", "train_churn_2"]);
  const graph = graphDerive(after);
  expect(graph.byName.split_customers_2?.value).toMatchObject({
    inputs: { data: "features_binned" },
    outputs: { train: "churn_train_2", test: "churn_test_2" },
  });
  expect(graph.byName.train_churn_2?.value).toMatchObject({
    inputs: { data: "churn_train_2" },
    outputs: { model: "churn_model_2" },
  });
  // A dataset that nothing in the clipboard writes is not pasted, because it would have no transform.
  expect(graph.byName.evaluation_2).toBeUndefined();
  expect(
    graphDerive(edits.nodesPaste(files, "flows/model.yaml", edits.nodesCopy(files, ["customers"])).files).byName
      .customers_2,
  ).toMatchObject({
    external: true,
  });
});

test("a transform moves to a new file with the entries of what it writes", () => {
  const after = edits.nodesMove(files, ["score_customers"], "flows/out.yaml");
  const graph = graphDerive(after);
  expect([graph.byName.score_customers?.file, graph.byName.churn_scores?.file]).toEqual([
    "flows/out.yaml",
    "flows/out.yaml",
  ]);
  expect(graph.nodes).toHaveLength(19);
  expect(after["flows/out.yaml"]).toMatch(/^datasets:\n {2}churn_scores:[\s\S]*\ntransforms:\n {2}score_customers:/);
});

test("a moved entry takes its comments along", () => {
  const commented = {
    ...files,
    "flows/model.yaml": files["flows/model.yaml"]!.replace(
      "path: ml/churn_scores.parquet",
      "path: ml/churn_scores.parquet # the whole table",
    ),
  };
  const after = edits.nodesMove(commented, ["churn_scores"], "flows/exports.yaml");
  expect(after["flows/exports.yaml"]).toContain("path: ml/churn_scores.parquet # the whole table");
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
  store.edit((now) => edits.nodesDelete(now, ["rate_by_plan"]));
  expect(useFlowDocument.getState().past).toHaveLength(2);
  store.undo();
  store.undo();
  const { base, files: now } = useFlowDocument.getState();
  expect(changedFiles(base, now)).toEqual([]);
  store.redo();
  expect(graphDerive(useFlowDocument.getState().files).byName.features?.value.description).toBe("abc");
});

describe("outputs that an op names", () => {
  const FLOW = "flows/orders.yaml";
  const start = `transforms:
  prepare:
    type: query
    inputs: {data: orders}
    outputs: {data: large}
    ops:
      - limit: 5
`;
  const outputsOf = (all: Files) => graphDerive(all).byName.prepare?.value.outputs;
  const filter = (rest: string) => ({ filter: { where: "a > 1", rest } });

  test("get a dataset, keep it under another name and lose it again", () => {
    const added = edits.opsSet({ [FLOW]: start }, "prepare", [{ limit: 5 }, filter("small")]);
    expect(outputsOf(added)).toEqual({ data: "large", small: "orders_small" });
    expect(graphDerive(added).byName.orders_small?.writer).toEqual({ name: "prepare", port: "small" });
    const renamed = edits.opsSet(added, "prepare", [{ limit: 5 }, filter("rest")]);
    expect(outputsOf(renamed)).toEqual({ data: "large", rest: "orders_small" });
    expect(edits.opsSet(renamed, "prepare", [{ limit: 5 }])).toEqual({ [FLOW]: start });
  });

  test("leave with their dataset, and the transform stays", () => {
    const join = { join: { with: "kinds", on: ["k"], unmatched: "lost", unmatched_with: "idle" } };
    const both = edits.opsSet({ [FLOW]: start }, "prepare", [filter("small"), join]);
    expect(edits.deletionOf(graphDerive(both), ["orders_small"])).toEqual(["orders_small"]);
    const after = edits.nodesDelete(both, ["orders_small", "orders_idle"]);
    expect(outputsOf(after)).toEqual({ data: "large", lost: "orders_lost" });
    expect(graphDerive(after).byName.prepare?.value.ops).toEqual([
      { filter: "a > 1" },
      { join: { with: "kinds", on: ["k"], unmatched: "lost" } },
    ]);
    expect(graphDerive(edits.nodesDelete(both, ["large"])).nodes).toEqual([]);
  });

  test("a port that is renamed is followed in every kind of join", () => {
    const ops = [
      { join_near: { with: "spots", at: ["a", "b"], to: ["a", "b"] } },
      { replace: { columns: ["a"], to: "x" } },
    ];
    const wired = edits.edgeAdd(edits.opsSet({ [FLOW]: start }, "prepare", ops), "spots", "prepare", "spots");
    const renamed = edits.portRename(wired, "prepare", "spots", "places");
    expect(graphDerive(renamed).byName.prepare?.value.ops).toEqual([
      { join_near: { with: "places", at: ["a", "b"], to: ["a", "b"] } },
      { replace: { columns: ["a"], to: "x" } },
    ]);
  });
});

describe("notes", () => {
  const FLOW = "flows/features.yaml";
  const notes = (from: Files) =>
    graphDerive(from).notes.map(({ name, text, near, color }) => [name, text, near, color]);

  test("are written into the flow, and leave no trace when they are gone", () => {
    const added = edits.noteAdd(files, FLOW, { text: "Weeks start\non Monday", near: "features" });
    expect(notes(added.files)).toEqual([["note", "Weeks start\non Monday", "features", "yellow"]]);
    const second = edits.noteAdd(added.files, FLOW, { text: "Free" });
    expect(second.id).toBe(`note:${FLOW}#note_2`);
    const blue = edits.noteSet(second.files, second.id, { color: "blue" });
    expect(notes(blue).at(-1)).toEqual(["note_2", "Free", "", "blue"]);
    expect(edits.noteSet(blue, second.id, { color: "yellow" })).toEqual(second.files);
    const gone = edits.noteDelete(edits.noteDelete(blue, second.id), added.id);
    expect(gone[FLOW]?.trimEnd()).toBe(files[FLOW]?.trimEnd());
  });

  test("follow the node that they stand beside", () => {
    const { files: noted } = edits.noteAdd(files, FLOW, { text: "Look", near: "features" });
    expect(notes(edits.nodeRename(noted, "features", "traits"))).toEqual([["note", "Look", "traits", "yellow"]]);
    expect(notes(edits.nodesDelete(noted, ["features"]))).toEqual([["note", "Look", "", "yellow"]]);
    const moved = edits.nodesMove(noted, ["join_features"], "flows/other.yaml");
    expect(graphDerive(moved).notes.map((note) => [note.file, note.near])).toEqual([["flows/other.yaml", "features"]]);
  });
});

test("a transform is left out of a build, also by the dataset that it writes", () => {
  const off = edits.nodesEnable(files, ["features", "train_churn", "customers"], false);
  expect(graphDerive(off).nodes.flatMap((node) => (node.enabled ? [] : [node.name]))).toEqual([
    "join_features",
    "train_churn",
  ]);
  expect(diff(files, off).added).toEqual(["enabled: false", "enabled: false"]);
  expect(edits.nodesEnable(off, ["features", "train_churn"], true)).toEqual(files);
});

test("a typed table has a line for each row, and an edit touches one of them", () => {
  const value = {
    values: {
      types: { fault: "String", minutes: "Int64" },
      rows: [
        ["brake", 20],
        ["01", null],
      ],
    },
  };
  const added = edits.datasetCreate(files, "flows/features.yaml", value, "times").files;
  const text = added["flows/features.yaml"] ?? "";
  expect(text).toContain(
    '  times:\n    values:\n      types: {fault: String, minutes: Int64}\n      rows:\n        - [brake, 20]\n        - ["01", null]',
  );
  const node = graphDerive(added).byName.times;
  expect([node?.typed, node?.external, node?.type]).toEqual([true, false, "input"]);
  const rows = [
    ["brake", 25],
    ["01", null],
    ["chain", 35],
  ];
  const after = edits.nodeSet(added, "times", ["values", "rows"], rows);
  expect(diff(added, after)).toEqual({ removed: ["- [brake, 20]"], added: ["- [brake, 25]", "- [chain, 35]"] });
  expect(edits.nodesPaste(files, "flows/model.yaml", edits.nodesCopy(added, ["times"])).names).toEqual(["times"]);
});
