import { expect, test } from "vitest";

import { type Files, graphDerive } from "@/entities/flow";

import { describe, missingIn, namesIn, partOf, proposalsOf } from "./descriptions";

const file = "flows/a.yaml";
const files: Files = {
  [file]: `datasets:
  orders:
    connection: files
    path: orders.parquet
    description: Every order
    columns:
      id: The order
  totals: # by customer
    checks:
      - unique: [id]
transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops: []
`,
};
const schemas = { orders: { id: "Int64", amount: "Float64" }, totals: { id: "Int64" } };
const graph = graphDerive(files);
const missing = missingIn(graph, schemas, namesIn(graph, ""));
const short = missing.map(({ node, own, columns }) => [node.name, own, columns]);

test("what has no description is found, for nodes and for columns", () => {
  expect(short).toEqual([
    ["orders", false, ["amount"]],
    ["sum_up", true, []],
    ["totals", true, ["id"]],
  ]);
  expect(missingIn(graph, schemas, ["orders"])).toHaveLength(1);
  expect(namesIn(graph, "flows/b.yaml")).toEqual([]);
});

test("a proposal that does not fit is dropped, and what has a description keeps it", () => {
  const proposals = proposalsOf(missing, [
    { node: "orders", description: "Something else", columns: { id: "No", amount: " Price in euros ", gone: "?" } },
    { node: "nope", description: "Nothing", columns: {} },
    { node: "sum_up", description: "Adds up the orders", columns: {} },
    { node: "totals", description: "", columns: {} },
  ]);
  expect(proposals).toEqual([
    { node: "orders", column: "amount", text: "Price in euros" },
    { node: "sum_up", column: "", text: "Adds up the orders" },
  ]);
  const after = describe(files, [...proposals, { node: "totals", column: "id", text: "The customer" }]);
  const { byName } = graphDerive(after);
  expect(byName.orders?.value.columns).toEqual({ id: "The order", amount: "Price in euros" });
  expect(byName.sum_up?.value.description).toBe("Adds up the orders");
  expect(byName.totals?.value.columns).toEqual({ id: "The customer" });
  expect(after[file]).toContain("# by customer");
});

test("a long list comes in parts that somebody can read", () => {
  const wide = missing
    .slice(0, 1)
    .flatMap((item) =>
      [30, 30, 5].map((count) => ({ ...item, columns: Array.from({ length: count }, (_, index) => `c${index}`) })),
    );
  expect(partOf(wide)).toHaveLength(1);
  expect(partOf([{ ...wide[0]!, columns: Array.from({ length: 99 }, String) }])).toHaveLength(1);
  expect(partOf(missing)).toHaveLength(3);
});
