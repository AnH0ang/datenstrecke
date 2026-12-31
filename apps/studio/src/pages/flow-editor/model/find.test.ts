import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";

import type { Known } from "./cards";
import { type Filter, filtersRead, functionText, nodesFind } from "./find";

const graph = graphDerive({
  "flows/one.yaml": `
datasets:
  orders: {connection: lake, path: orders.csv}
  cleaned:
    description: Without tests
    checks: [{expr: "amount >= 0"}]
transforms:
  clean:
    type: query
    inputs: {data: orders}
    outputs: {data: cleaned}
    ops:
      - filter: "status = 'paid'"
      - with_columns: {net: amount / 1.19}
  totals_sql: {type: sql, inputs: {t: cleaned}, outputs: {data: totals}, query: "SELECT SUM(net) FROM t"}
  off: {type: sync, inputs: {data: totals}, outputs: {data: copy}, enabled: false}
`,
  "flows/two.yaml": `
transforms:
  own: {type: python, inputs: {totals: totals}, outputs: {data: owned}, code: "def own(totals): return totals.head()"}
  shared: {type: python, inputs: {totals: totals}, outputs: {data: shared_out}, function: "steps.a:shared"}
`,
});
const step = (settled: boolean, action = "build") => ({ settled, action, reason: "inputs changed" });
const known = {
  check: {
    diagnostics: [{ severity: "warning", node: "cleaned", message: "", file: "", line: 1, field: "", code: "" }],
    schemas: { orders: { amount: "Float64", status: "String" } },
    steps: { clean: step(true, "reuse"), totals_sql: step(false), off: step(true, "keep"), shared: step(false) },
  },
  states: { clean: { last_status: "built" }, totals_sql: { last_status: "failed", last_error: "Boom" } },
  run: undefined,
} as unknown as Known;
const find = (text: string, filters: Filter[] = [], flow = "") =>
  nodesFind({ graph, flow, known, code: { "steps.a:shared": "return totals.unique()" }, wanted: { text, filters } });
const hits = (...wanted: Parameters<typeof find>) => find(...wanted)?.hits.map(({ node, where }) => [node, where]);

test("nobody searches for nothing", () => expect(find("  ")).toBeUndefined());

test("a text is found in names, columns, expressions, SQL and code", () => {
  expect(hits("order")).toEqual([["orders", ""]]);
  expect(hits("STATUS")).toEqual([
    ["orders", "a column"],
    ["clean", "step 1, Filter rows"],
  ]);
  expect(hits("net")).toEqual([
    ["clean", "step 2, Add columns"],
    ["totals_sql", "SQL"],
  ]);
  expect(hits("amount >=")).toEqual([["cleaned", "check 1"]]);
  expect(hits(".head(")).toEqual([["own", "Python code"]]);
  expect(hits("unique(")).toEqual([["shared", "the code of steps.a:shared"]]);
  expect(hits("without")).toEqual([["cleaned", "its description"]]);
});

test("a state finds the steps in it, and what they write goes with them", () => {
  expect(hits("", ["failed"])).toEqual([["totals_sql", ""]]);
  expect(hits("", ["stale"])).toEqual([
    ["totals_sql", ""],
    ["shared", ""],
  ]);
  expect([...(find("", ["stale"])?.lit ?? [])].toSorted()).toEqual(["shared", "shared_out", "totals", "totals_sql"]);
  expect(hits("", ["disabled"])).toEqual([["off", ""]]);
  expect(hits("", ["warnings"])).toEqual([["cleaned", ""]]);
});

test("several states add up, and a text narrows them down", () => {
  expect(hits("", ["disabled", "warnings"])).toEqual([
    ["cleaned", ""],
    ["off", ""],
  ]);
  expect(hits("sum(", ["stale"])).toEqual([["totals_sql", "SQL"]]);
  expect(hits("sum(", ["disabled"])).toEqual([]);
});

test("the page of one flow says how much there is in the others", () => {
  expect(find("", ["stale"], "flows/one.yaml")).toMatchObject({ hits: [{ node: "totals_sql" }], elsewhere: 1 });
});

test("an address holds only states that exist", () => {
  expect(filtersRead("stale,moon,failed")).toEqual(["failed", "stale"]);
  expect(filtersRead(undefined)).toEqual([]);
});

test("a function ends where the next one starts", () => {
  const source = "import x\n\ndef one(\n    a,\n) -> int:\n    return 1\n\n\ndef two():\n    return 2\n";
  expect(functionText(source, 3)).toBe("def one(\n    a,\n) -> int:\n    return 1\n\n");
  expect(functionText(source, 9)).toBe("def two():\n    return 2\n");
});
