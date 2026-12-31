import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";

import { columnsLeftOut, fixtureFiles, testProblems, testsDrafted } from "./flow-tests";

const FLOW = `transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops: []
`;
const node = graphDerive({ "flows/a.yaml": FLOW }).byName.sum_up!;
const SCHEMAS = { orders: { id: "Int64", kind: "String", note: "String" }, totals: { kind: "String", n: "UInt32" } };
const given = (values = {}) => ({
  name: "Refunds are left out!",
  protects: "A refund would lower the sales",
  inputs: {
    data: [
      { id: 1, kind: 'a "b", c' },
      { id: 2, kind: null, note: "" },
    ],
  },
  expect: { data: [{ kind: "a", n: 1 }] },
  ...values,
});

test("rows become files that a person can read in a diff", () => {
  const [draft] = testsDrafted("sum_up", [given()], { names: [], paths: [] });
  expect(draft?.test).toEqual({
    name: "refunds_are_left_out",
    transform: "sum_up",
    inputs: { data: "fixtures/refunds_are_left_out_data.csv" },
    expect: { data: "fixtures/refunds_are_left_out_expected.csv" },
  });
  expect(fixtureFiles([draft!])).toEqual({
    "tests/fixtures/refunds_are_left_out_data.csv": 'id,kind,note\n1,"a ""b"", c",\n2,,""\n',
    "tests/fixtures/refunds_are_left_out_expected.csv": "kind,n\na,1\n",
  });
  // The person sees the same cells as the file has.
  expect(draft?.fixtures[0]?.rows).toEqual([
    ["1", 'a "b", c', null],
    ["2", null, ""],
  ]);
});

test("lists and codes that look like numbers need another format", () => {
  const rows = [{ code: "01067", tags: ["x", "y"] }, { code: "80331" }];
  const [draft] = testsDrafted("t", [given({ inputs: { data: rows } })], { names: [], paths: [] });
  const [path, text] = Object.entries(fixtureFiles([draft!]))[0]!;
  expect(path).toMatch(/_data\.json$/);
  expect(JSON.parse(text)).toEqual([rows[0], { code: "80331", tags: null }]);
});

test("nothing that is there is written over", () => {
  const there = { names: ["refunds_are_left_out"], paths: ["tests/fixtures/refunds_are_left_out_2_data.csv"] };
  const drafts = testsDrafted("sum_up", [given(), given()], there);
  expect(drafts.map((draft) => draft.test.name)).toEqual(["refunds_are_left_out_3", "refunds_are_left_out_4"]);
});

test("what does not fit the transform is named before anything runs", () => {
  expect(testProblems(node, SCHEMAS, given())).toEqual([]);
  expect(columnsLeftOut(node, SCHEMAS, given({ inputs: { data: [{ id: 1 }] } }))).toEqual(["kind", "note"]);
  const wrong = given({ inputs: { rows: [{ id: 1 }] }, expect: { data: [{ total: 1 }] } });
  expect(testProblems(node, SCHEMAS, wrong)).toEqual([
    "Refunds are left out!: the input data has no rows",
    "Refunds are left out!: there is no port rows, only data",
    "Refunds are left out!: data has no column total. It has kind, n",
  ]);
  const long = given({ inputs: { data: Array.from({ length: 21 }, (_, id) => ({ id })) }, expect: {} });
  expect(testProblems(node, SCHEMAS, long)).toHaveLength(2);
});
