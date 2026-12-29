import { describe, expect, test } from "vitest";

import { columnCarry } from "./carry";
import { columnEdits, editsApply } from "./columns";
import * as edits from "./edits";
import { type Files, graphDerive, TRANSFORM_TYPES } from "./graph";
import { isSingle, SINGLES } from "./ports";
import { singleField, singleOp, singleSet } from "./single";

const FILE = "flows/main.yaml";
const flow = (text: string): Files => ({
  [FILE]: `datasets:
  orders: {connection: files, path: orders.csv}
  customers: {connection: files, path: customers.csv}
transforms:
${text}`,
});
const JOIN = flow(`  join_orders:
    type: join
    inputs: {data: orders, other: customers}
    outputs: {data: joined}
    on: [id]   # the number of the customer
    how: left
`);
const FILTER = flow(`  filter_orders:
    type: filter
    inputs: {data: orders}
    outputs: {data: large}
    where: amount > 1
`);
const node = (files: Files, name: string) => graphDerive(files).byName[name]!;

describe("a transform that is one op", () => {
  test("has the form of the op, with its ports in the place of the names", () => {
    expect(singleOp(node(JOIN, "join_orders"))).toEqual({ join: { with: "other", on: ["id"], how: "left" } });
    expect(singleOp(node(FILTER, "filter_orders"))).toEqual({ filter: "amount > 1" });
    const stacked = flow(
      "  add: {type: concat, inputs: {data: orders, b: customers, c: orders}, outputs: {data: all}}\n",
    );
    expect(singleOp(node(stacked, "add"))).toEqual({ concat: { with: ["b", "c"] } });
    expect([singleField("filter", "where"), singleField("join", "on"), singleField("top", "")]).toEqual([
      "filter",
      "join.on",
      "top",
    ]);
  });

  test("is written back with one changed line, and keeps its comments", () => {
    const after = singleSet(JOIN, "join_orders", { join: { with: "other", on: ["id"], how: "inner" } });
    expect(after[FILE]).toBe(JOIN[FILE]!.replace("how: left", "how: inner"));
    const where = singleSet(FILTER, "filter_orders", { filter: "amount > 2" });
    expect(where[FILE]).toBe(FILTER[FILE]!.replace("> 1", "> 2"));
    expect(singleSet(JOIN, "join_orders", singleOp(node(JOIN, "join_orders")))).toBe(JOIN);
  });

  test("has a name for a setting that is only a number in a query", () => {
    const files = flow("  cut: {type: limit, inputs: {data: orders}, outputs: {data: some}, rows: 10}\n");
    expect(singleOp(node(files, "cut"))).toEqual({ limit: 10 });
    expect(node(singleSet(files, "cut", { limit: 5 }), "cut").value.rows).toBe(5);
    expect(singleField("limit", "rows")).toBe("limit");
  });

  test("gets a dataset for the rows that it leaves out, and loses it again", () => {
    const on = singleSet(FILTER, "filter_orders", { filter: { where: "amount > 1", rest: "rest" } });
    expect(node(on, "filter_orders").value).toMatchObject({
      outputs: { data: "large", rest: "orders_rest" },
      where: "amount > 1",
    });
    expect(singleOp(node(on, "filter_orders"))).toEqual({ filter: { where: "amount > 1", rest: "rest" } });
    expect(singleSet(on, "filter_orders", { filter: "amount > 1" })).toEqual(FILTER);
    // On the canvas, the dataset goes alone, and the transform with the dataset that it is there for.
    expect(edits.nodesDelete(on, ["orders_rest"])).toEqual(FILTER);
    expect(edits.deletionOf(graphDerive(on), ["large"]).toSorted()).toEqual(["filter_orders", "large", "orders_rest"]);
    const both = { with: "other", on: ["id"], how: "left", unmatched: "x", unmatched_with: "y" };
    expect(node(singleSet(JOIN, "join_orders", { join: both }), "join_orders").value.outputs).toEqual({
      data: "joined",
      unmatched: "orders_unmatched",
      unmatched_other: "orders_unmatched_other",
    });
  });

  test("starts with a name, its ports and settings to fill in", () => {
    for (const type of TRANSFORM_TYPES.filter(isSingle)) {
      const { files, name } = edits.transformCreate(flow(""), FILE, type, "orders");
      const made = node(files, name);
      expect(made.inputs.map((slot) => slot.port)).toEqual(Object.keys(SINGLES[type]!.ports.inputs));
      expect(made.inputs[0]?.data).toBe("orders");
      expect(made.outputs[0]?.data).toMatch(/^orders_/);
    }
  });

  test("follows a renamed column, on the side that has it", () => {
    const after = `  sort_joined: {type: sort, inputs: {data: joined}, outputs: {data: sorted}, order: [id DESC, amount]}
  top_lost: {type: top, inputs: {data: lost}, outputs: {data: best}, rows: 1, by: [id], order: [amount DESC]}
`;
    const text = JOIN[FILE]!.replace("{data: joined}", "{data: joined, unmatched: lost}") + after;
    const files = { [FILE]: text };
    const carry = (dataset: string, from: string, to: string) => {
      const { edits: found } = columnCarry(graphDerive(files), dataset, from, to, { schemas: {}, ops: {} });
      return graphDerive(editsApply(files, found)).byName;
    };
    const keyed = carry("orders", "id", "customer");
    expect(keyed.join_orders?.value).toMatchObject({ left_on: ["customer"], right_on: ["id"], how: "left" });
    expect(keyed.join_orders?.value).not.toHaveProperty("on");
    expect(keyed.join_orders?.value).not.toHaveProperty("with");
    expect(keyed.sort_joined?.value.order).toEqual(["customer DESC", "amount"]);
    expect(keyed.top_lost?.value.by).toEqual(["customer"]);
    expect(carry("orders", "amount", "paid").top_lost?.value.order).toEqual(["paid DESC"]);
    expect(columnEdits(graphDerive(files), "amount", "paid").map((item) => item.after)).toEqual(["paid", "paid DESC"]);
  });

  test("follows a renamed column as far as it stays a column", () => {
    const files = flow(`  melt:
    {type: unpivot, inputs: {data: orders}, outputs: {data: long}, on: [amount], index: [id], value_name: amount}
  sort_long: {type: sort, inputs: {data: long}, outputs: {data: sorted}, order: [id, amount]}
  turn: {type: transpose, inputs: {data: orders}, outputs: {data: turned}, names: id, columns: [amount]}
`);
    const carry = (from: string, to: string) => {
      const found = columnCarry(graphDerive(files), "orders", from, to, { schemas: {}, ops: {} });
      return { nodes: graphDerive(editsApply(files, found.edits)).byName, notes: found.notes.map((item) => item.node) };
    };
    const paid = carry("amount", "paid");
    expect(paid.nodes.melt?.value).toMatchObject({ on: ["paid"], index: ["id"], value_name: "amount" });
    expect(paid.nodes.sort_long?.value.order).toEqual(["id", "amount"]);
    // The values of a column are no columns, also when they are called like one.
    expect(paid.nodes.turn?.value.columns).toEqual(["amount"]);
    expect(paid.notes).toEqual(["melt", "turn"]);
    const keyed = carry("id", "key");
    expect(keyed.nodes.sort_long?.value.order).toEqual(["key", "amount"]);
    expect(keyed.nodes.turn?.value.names).toBe("key");
  });
});
