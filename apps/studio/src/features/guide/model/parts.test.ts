import { expect, test } from "vitest";

import { builtOf, subjectsOf } from "./parts";

type Node = Parameters<typeof subjectsOf>[0][number];

const snapshot = {} as Node["snapshot"];
const node = (name: string, rest: Partial<Node> = {}): Node => ({
  node: name,
  role: "dataset",
  kind: "table",
  transform: "make",
  flow: "flows/features.yaml",
  snapshot: null,
  ...rest,
});

const CHURN = [
  node("customers", { transform: "" }),
  node("activity"),
  node("features"),
  node("churn_model", { kind: "model", flow: "flows/model.yaml" }),
];

test("the guide shows the churn example, or else what comes first", () => {
  expect(subjectsOf(CHURN, [{ name: "churn" }])).toEqual({
    dataset: "features",
    flow: "flows/features.yaml",
    model: "churn_model",
    report: "churn",
  });
  expect(subjectsOf([node("sales")], [])).toMatchObject({ dataset: "sales", model: undefined, report: undefined });
  expect(subjectsOf([], [])).toMatchObject({ dataset: undefined });
});

test("a page has data as soon as its own dataset is built, and a report when all of them are", () => {
  const half = CHURN.map((item) => (item.node === "features" ? { ...item, snapshot } : item));
  expect(builtOf(CHURN, true)).toEqual({ dataset: false, model: false, report: false });
  expect(builtOf(half, true)).toEqual({ dataset: true, model: false, report: false });
  expect(
    builtOf(
      CHURN.map((item) => ({ ...item, snapshot })),
      false,
    ),
  ).toEqual({ dataset: true, model: true, report: true });
  // A project that nobody has built, or whose build has failed at once.
  expect(builtOf(CHURN, false).report).toBe(false);
});
