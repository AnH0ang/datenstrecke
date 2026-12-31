import { describe, expect, test } from "vitest";

import * as edits from "./edits";
import { type Files, graphDerive } from "./graph";
import { argumentAdd, codeRead, codeTemplate } from "./python";

const ports = (code: string) => {
  const read = codeRead(code);
  return read && { inputs: read.inputs, ports: read.ports, params: read.params };
};

describe("the signature", () => {
  test("arguments are inputs and settings, the result is the output", () => {
    const code = `
import polars as pl
from datenstrecke import Context, Model


def helper(rows: pl.LazyFrame) -> pl.LazyFrame:
    return rows


def score(
    model: Model,  # not (this, one
    customers: "pl.DataFrame",
    ctx: Context,
    *,
    label: str = "a, b)",
    edges: dict[str, int] = {"x": 1},
) -> pl.DataFrame:
    return model.predict(helper(customers))


def untyped(x):
    return x
`;
    expect(ports(code)).toEqual({
      inputs: { model: "model", customers: "eager" },
      ports: { data: "table" },
      params: ["label", "edges"],
    });
  });

  test("a TypedDict names several results", () => {
    const code = `
class Parts(TypedDict):
    """Two of them."""

    model: Model
    rest: pl.LazyFrame
    count: int


def cut(orders: pl.DataFrame) -> Parts: ...
`;
    expect(ports(code)).toEqual({
      inputs: { orders: "eager" },
      ports: { model: "model", rest: "table" },
      params: [],
    });
  });

  test("text in the code is no signature", () => {
    expect(codeRead('"""\ndef f(a: pl.LazyFrame) -> pl.LazyFrame:\n"""\n')).toBeNull();
    expect(codeRead("def f(a: pl.LazyFrame")).toBeNull();
    expect(codeRead("def f(a) -> int:\n    return 1\n")).toBeNull();
  });
});

describe("a new argument", () => {
  const head = (code: string, name = "kinds", kind: "table" | "model" = "table") => argumentAdd(code, name, kind);

  test("goes behind the last input", () => {
    expect(head("def f(a: pl.LazyFrame, *, n: int = 1) -> pl.LazyFrame: ...")).toBe(
      "def f(a: pl.LazyFrame, kinds: pl.LazyFrame, *, n: int = 1) -> pl.LazyFrame: ...",
    );
    expect(head("def f(a: pl.DataFrame) -> pl.DataFrame: ...")).toContain("(a: pl.DataFrame, kinds: pl.DataFrame)");
    expect(head("def f() -> pl.LazyFrame: ...")).toContain("def f(kinds: pl.LazyFrame)");
    expect(head("def f(*, n: int) -> pl.LazyFrame: ...")).toContain("def f(kinds: pl.LazyFrame, *, n: int)");
  });

  test("keeps the lines of a wrapped signature", () => {
    expect(head("def f(\n    a: pl.LazyFrame,  # rows\n) -> pl.LazyFrame: ...")).toBe(
      "def f(\n    a: pl.LazyFrame,\n    kinds: pl.LazyFrame,  # rows\n) -> pl.LazyFrame: ...",
    );
  });

  test("a model brings its import", () => {
    expect(head("def f(a: pl.DataFrame) -> pl.DataFrame: ...", "best", "model")).toBe(
      "from datenstrecke import Model\ndef f(a: pl.DataFrame, best: Model) -> pl.DataFrame: ...",
    );
  });
});

describe("a python transform with its code in the flow", () => {
  const start: Files = {
    "flows/main.yaml": `datasets:
  orders: {connection: files, path: orders.parquet}

  kinds: {connection: files, path: kinds.csv}

transforms:
  fit:
    type: train
    inputs: {data: orders}
    outputs: {model: best}
    target: x
    estimator: a.B
`,
  };
  const create = (from: string) => {
    const { files, name } = edits.transformCreate(start, "flows/main.yaml", "python", from);
    return { files, name, node: graphDerive(files).byName[name]! };
  };
  const wires = (files: Files, name: string) =>
    graphDerive(files).byName[name]!.inputs.map((slot) => [slot.port, slot.data, slot.required]);

  test("starts with a function that reads the dataset", () => {
    const { files, node } = create("orders");
    expect(node.value.code).toBe(codeTemplate("run_orders", [{ port: "orders", kind: "table" }]));
    expect(node.inputs).toMatchObject([{ port: "orders", data: "orders", kind: "table", fixed: true }]);
    expect(node.outputs).toMatchObject([{ port: "data", data: "orders_processed" }]);
    expect(files["flows/main.yaml"]).toContain(`    code: |
      import polars as pl


      def run_orders(orders: pl.LazyFrame) -> pl.LazyFrame:
          return orders
`);
  });

  test("starts with an open input, or with a model and the rows to score", () => {
    expect(create("").node.inputs).toMatchObject([{ port: "data", data: "", required: true }]);
    const { node } = create("best");
    expect(node.inputs).toMatchObject([
      { port: "model", data: "best", kind: "model" },
      { port: "data", data: "", kind: "table" },
    ]);
    expect(node.value.code).toContain("return model.predict(data)");
  });

  test("a new wire is a new argument", () => {
    const { files, name } = create("orders");
    const after = edits.edgeAdd(files, "kinds", name);
    expect(wires(after, name)).toEqual([
      ["orders", "orders", true],
      ["kinds", "kinds", true],
    ]);
    expect(graphDerive(after).byName[name]!.value.code).toContain("(orders: pl.LazyFrame, kinds: pl.LazyFrame)");
    // Without its wire the argument stays, and asks for a dataset.
    expect(wires(edits.edgeDelete(after, name, "kinds"), name)).toEqual([
      ["orders", "orders", true],
      ["kinds", "", true],
    ]);
  });

  test("the wire follows an argument that gets another name", () => {
    const { files, name, node } = create("orders");
    const code = String(node.value.code);
    let after = files;
    // Letter by letter, as it is typed.
    for (const step of ["order", "", "s", "sa", "sales"])
      after = edits.codeSet(after, name, code.replace("(orders:", `(${step}:`));
    expect(wires(after, name)).toEqual([["sales", "orders", true]]);
    after = edits.codeSet(after, name, code.replace("-> pl.LazyFrame", "-> Model"));
    expect(graphDerive(after).byName[name]!.outputs).toMatchObject([{ port: "model", data: "orders_processed" }]);
  });

  test("it can change to a function of the project and back", () => {
    const { files, name } = create("orders");
    const other = edits.codeSwitch(files, name, false);
    expect(graphDerive(other).byName[name]!.value).toMatchObject({ function: "", inputs: { orders: "orders" } });
    expect(graphDerive(other).byName[name]!.value).not.toHaveProperty("code");
    expect(edits.codeSwitch(other, name, true)).toEqual(files);
  });

  test("a copy has code of its own", () => {
    const { files, name } = create("orders");
    const { files: after, names } = edits.nodesPaste(files, "flows/main.yaml", edits.nodesCopy(files, [name]));
    const changed = edits.codeSet(after, names[0]!, "x = 1\n");
    expect(graphDerive(changed).byName[name]!.value.code).toContain("def run_orders");
  });
});
