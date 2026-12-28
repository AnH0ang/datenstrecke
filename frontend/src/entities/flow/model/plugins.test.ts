import { afterEach, beforeEach, expect, test } from "vitest";

import { transformCreate } from "./edits";
import { connectionProblem, graphDerive, TRANSFORM_TYPES } from "./graph";
import { isLazy } from "./ports";
import { pluginsLearn, pluginsRead } from "./plugins";

const table = { kind: "table", required: true } as const;
const definitions = {
  Sort: { properties: { type: { const: "sort" } }, ports: { inputs: {}, outputs: {}, more: null } },
  FillDays: {
    description: "Adds a row for each day\nthat is missing. Its other columns are null.",
    properties: {
      type: { const: "fill_days" },
      outputs: { type: "object" },
      on: { type: "string", format: "column" },
      every: { $ref: "#/$defs/Every" },
      most: { type: "integer", minimum: 0 },
      extra: { type: "string", default: "" },
    },
    required: ["outputs", "on", "every", "most"],
    ports: { inputs: { data: table }, outputs: { data: "table" }, more: null },
    lazy: true,
  },
  Every: { enum: ["day", "week"], type: "string" },
  Compare: {
    properties: { type: { const: "compare" } },
    ports: { inputs: { model: { kind: "model", required: true } }, outputs: null, more: table },
  },
  Dataset: { properties: { path: { type: "string" } } },
};

const FILES = {
  "flows/main.yaml": "transforms:\n  copy:\n    type: sync\n    inputs: {data: visits}\n    outputs: {data: copied}\n",
};

beforeEach(() => void pluginsLearn(pluginsRead(definitions, TRANSFORM_TYPES)));
afterEach(() => void pluginsLearn([]));

test("a type that the Studio does not know says what it is, and what a new one starts with", () => {
  expect(pluginsRead(definitions, TRANSFORM_TYPES)).toEqual([
    {
      type: "fill_days",
      about: "Adds a row for each day that is missing",
      ports: definitions.FillDays.ports,
      lazy: true,
      starts: { on: "", every: "day", most: 0 },
    },
    { type: "compare", about: "", ports: definitions.Compare.ports, lazy: false, starts: {} },
  ]);
  expect([isLazy("fill_days"), isLazy("compare"), isLazy("sort"), isLazy("train")]).toEqual([true, false, true, false]);
});

test("a new transform of a plugin is wired by its ports", () => {
  const { files, name } = transformCreate(FILES, "flows/main.yaml", "fill_days", "copied");
  const { byName } = graphDerive(files);
  expect(name).toBe("fill_days_copied");
  expect(byName[name]?.value).toEqual({
    type: "fill_days",
    inputs: { data: "copied" },
    outputs: { data: "copied_result" },
    on: "",
    every: "day",
    most: 0,
  });
  expect(byName.copied_result?.kind).toBe("table");
});

test("a dataset that no port takes is left out, and one that a further input takes gets its own port", () => {
  const { files, name } = transformCreate(FILES, "flows/main.yaml", "compare", "copied");
  const graph = graphDerive(files);
  expect(graph.byName[name]?.inputs.map(({ port, data, fixed }) => [port, data, fixed])).toEqual([
    ["model", "", true],
    ["copied", "copied", false],
  ]);
  expect(connectionProblem(graph, "copied", name, "model")).toBe(
    "The input model takes a model, and copied is a table",
  );
});
