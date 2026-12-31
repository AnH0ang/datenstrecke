import { expect, test } from "vitest";

import { graphDerive } from "./graph";
import { stepsAlone, stepsCopy, stepsPaste } from "./steps";

const files = {
  "flows/main.yaml": `datasets:
  orders: {connection: files, path: orders.parquet}
  plans: {connection: files, path: plans.csv}
transforms:
  first:
    type: query
    inputs: {data: orders, p: plans}
    outputs: {data: one}
    ops:
      # Only what was paid.
      - filter: amount > 0
      - join: {with: p, on: [plan], how: left}
  second:
    type: query
    inputs: {data: one}
    outputs: {data: two}
    ops:
      - limit: 5
`,
};
const value = (all: Record<string, string>, name: string) => graphDerive(all).byName[name]?.value ?? {};
const first = value(files, "first") as { ops: Record<string, unknown>[]; inputs: Record<string, string> };

test("copied steps bring the inputs of their joins along", () => {
  const text = stepsCopy(first.ops, first.inputs);
  expect(text).toContain("inputs:\n  p: plans\nops:\n  - filter: amount > 0\n  - join:\n");
  const { files: pasted, count } = stepsPaste(files, "second", 0, text);
  expect(count).toBe(2);
  expect(value(pasted, "second")).toMatchObject({
    inputs: { data: "one", p: "plans" },
    ops: [{ filter: "amount > 0" }, { join: { with: "p" } }, { limit: 5 }],
  });
});

test("a pasted join reads through the input that is there", () => {
  const wired = {
    "flows/main.yaml": files["flows/main.yaml"].replace(
      "{data: one}\n    outputs: {data: two}",
      "{data: one, prices: plans}\n    outputs: {data: two}",
    ),
  };
  const { files: pasted } = stepsPaste(wired, "second", 1, stepsCopy(first.ops.slice(1), first.inputs));
  expect(value(pasted, "second")).toMatchObject({
    inputs: { data: "one", prices: "plans" },
    ops: [{ limit: 5 }, { join: { with: "prices" } }],
  });
});

test("a name that is taken by another dataset gets a number", () => {
  const taken = {
    "flows/main.yaml": files["flows/main.yaml"].replace(
      "{data: one}\n    outputs: {data: two}",
      "{data: one, p: orders}\n    outputs: {data: two}",
    ),
  };
  const { files: pasted } = stepsPaste(taken, "second", 1, stepsCopy(first.ops.slice(1), first.inputs));
  expect(value(pasted, "second")).toMatchObject({
    inputs: { data: "one", p: "orders", p_2: "plans" },
    ops: [{ limit: 5 }, { join: { with: "p_2" } }],
  });
});

test("a bare list is taken too, and other text changes nothing", () => {
  expect(stepsPaste(files, "second", 0, "- drop: [x]\n").count).toBe(1);
  for (const text of ["", "hello", "ops: []", "ops: [1]", "transforms: {}", "a: [", "- 1"])
    expect(stepsPaste(files, "second", 0, text)).toEqual({ files, count: 0 });
});

test("a copy writes no output of its own, because the original does", () => {
  const split = [
    { filter: { where: "amount > 0", rest: "small" }, comment: "Paid ones", enabled: false },
    { join: { with: "p", on: ["plan"], unmatched: "lost" } },
  ];
  const { files: pasted } = stepsPaste(files, "second", 1, stepsCopy(split, first.inputs));
  expect(value(pasted, "second")).toMatchObject({
    outputs: { data: "two" },
    ops: [
      { limit: 5 },
      { filter: "amount > 0", comment: "Paid ones", enabled: false },
      { join: { with: "p", on: ["plan"] } },
    ],
  });
  expect(stepsAlone(split)[1]).toEqual({ join: { with: "p", on: ["plan"] } });
});
