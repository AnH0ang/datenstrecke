import { expect, it } from "vitest";

import type { ReportItem } from "./report";
import { itemsUsing } from "./uses";

const items: ReportItem[] = [
  { type: "text", text: "amount" },
  { type: "chart", title: "Sales", dataset: "orders", kind: "bar", x: "day", y: "amount" },
  { type: "table", dataset: "orders", filters: [{ column: "amount", op: "gt", value: "5" }] },
  { type: "chart", title: "By kind", query: "SELECT o.kind, SUM(o.amount) AS total FROM orders AS o GROUP BY o.kind" },
  { type: "chart", title: "Others", query: "SELECT amount AS n FROM people" },
];

it("finds a column in the settings, the filters and the queries of a report", () => {
  expect(itemsUsing(items, "orders", "amount")).toEqual([
    { label: "Sales", text: "amount" },
    { label: "Item 3", text: "amount" },
    { label: "By kind", text: "amount" },
  ]);
  expect(itemsUsing(items, "orders", "day").map((place) => place.label)).toEqual(["Sales"]);
  // A name that the query gives to its result is no column of the dataset.
  expect(itemsUsing(items, "orders", "total")).toEqual([]);
});

it("finds a column in the totals, the shares and the colors of a table", () => {
  const table: ReportItem = {
    type: "table",
    title: "Orders",
    dataset: "orders",
    shares: ["amount"],
    totals: [{ column: "items" }],
    subtotals: "kind",
    colors: [{ column: "margin", op: "lt", value: 0 }],
  };
  const used = ["amount", "items", "kind", "margin", "id"].filter((name) => itemsUsing([table], "orders", name).length);
  expect(used).toEqual(["amount", "items", "kind", "margin"]);
});

it("finds everything that shows a dataset", () => {
  expect(itemsUsing(items, "orders", "").map((place) => place.label)).toEqual(["Sales", "Item 3", "By kind"]);
  expect(itemsUsing(items, "people", "").map((place) => place.label)).toEqual(["Others"]);
});
