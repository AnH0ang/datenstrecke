import { expect, test } from "vitest";

import type { Grid } from "@/shared/lib/arrow";

import { columnsOrder, gridView, PLAIN } from "./view";

const grid: Grid = {
  columns: ["id", "plan", "spend"].map((name) => ({ name, type: "String", numeric: name !== "plan" })),
  rows: [
    [1, "basic", 1234.5],
    [2, "pro", null],
    [3, null, 12],
  ],
};
const shown = (view: Partial<typeof PLAIN>) => {
  const found = gridView(grid, { ...PLAIN, ...view });
  return [found.columns.map((column) => column.name).join(" "), found.rows];
};

test("a plain view shows everything as it is", () => {
  expect(gridView(grid, PLAIN)).toEqual(grid);
});

test("columns are hidden and reordered together with their values", () => {
  expect(shown({ order: ["spend", "id"], hidden: ["id"] })).toEqual([
    "spend plan",
    [
      [1234.5, "basic"],
      [null, "pro"],
      [12, null],
    ],
  ]);
});

test("a column that a step has added comes after the ones that were put in order", () => {
  expect(columnsOrder(["id", "new", "plan"], ["plan", "gone", "id"])).toEqual(["plan", "id", "new"]);
});

test("rows are found by what the visible columns show", () => {
  expect(shown({ text: "PRO" })[1]).toEqual([[2, "pro", null]]);
  expect(shown({ text: "1,234" })[1]).toEqual([[1, "basic", 1234.5]]);
  expect(shown({ text: "1234" })[1]).toEqual([[1, "basic", 1234.5]]);
  expect(shown({ text: "null" })[1]).toHaveLength(2);
  expect(shown({ text: "pro", hidden: ["plan"] })[1]).toEqual([]);
});
