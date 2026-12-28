import { expect, test } from "vitest";

import { briefOf, codesNew, toolTitle } from "./tools";

const flow = (code: string) => ({
  "flows/a.yaml": `transforms:\n  run: {type: python, inputs: {}, outputs: {data: out}, code: "${code}"}\n`,
});

test("new code is found, and code that was there is not", () => {
  expect(codesNew({}, flow("def run(): ..."))).toEqual([{ name: "run", code: "def run(): ..." }]);
  expect(codesNew(flow("def run(): ..."), flow("def run(): ..."))).toEqual([]);
  expect(codesNew(flow("def run(): ..."), flow("def run(): 1"))).toHaveLength(1);
});

test("a step has words, also before its input is complete", () => {
  expect(toolTitle("dataset_get", { name: "events" })).toBe("Looked at events");
  expect(toolTitle("dataset_get", undefined)).toBe("Looked at a dataset");
  expect(toolTitle("schema_get", { parts: ["Join"] })).toBe("Read about Join");
});

test("a column in a few words, without its values when those may not be sent", () => {
  expect(briefOf("Int64", { distinct: 50, nulls: 2, min: 1, max: 60 })).toBe("Int64, 50 different, 2 missing, 1 to 60");
  expect(briefOf("Int64", { distinct: 50, nulls: 0 })).toBe("Int64, 50 different");
  expect(briefOf("String", undefined)).toBe("String");
});
