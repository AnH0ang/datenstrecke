import { expect, it } from "vitest";

import type { ReportItem } from "@/entities/report";

import { answerFit, cellText, labelAt, numberOf, painter, type TableAnswer, tableNote, totalText } from "./listing";

const column = (name: string, type = "Int64", whole: number | null = null) => ({ name, type, whole });
const total = (name: string, value: number | null, measure = "sum") => ({ column: name, measure, value });

const answer: TableAnswer = {
  columns: [column("shop", "String"), column("sold", "Int64", 200), column("price", "Float64")],
  rows: [
    ["Ulm", 50, 1.5],
    ["Bonn", null, -2],
  ],
  total: 7,
  totals: [total("sold", 200), total("price", 3.25, "mean")],
  subtotals: [{ column: "shop", after: 1, totals: [total("sold", 80), total("price", 1.5, "mean")] }],
};
const item: ReportItem = {
  type: "table",
  dataset: "sales",
  shares: ["sold"],
  totals: [{ column: "sold" }, { column: "price", measure: "mean" }],
  subtotals: "shop",
};

it("shows a share in the place of the number, of the total that the server knows", () => {
  const sold = column("sold", "Int64", 200);
  expect([50, 0, 0.01, -20, 400, null].map((cell) => cellText(cell, sold))).toEqual([
    "25.0%",
    "0.0%",
    "< 0.1%",
    "-10.0%",
    "200.0%",
    "–",
  ]);
  // A decimal comes as a text, so that no digit is lost on the way.
  expect(cellText("12.50", column("sold", "Decimal(10, 2)", 50))).toBe("25.0%");
  expect(cellText(3, column("sold", "Int64", 0))).toBe("–");
  expect(cellText(1234.5, column("sold", "Float64"))).toBe("1,235");
  expect(cellText("2026-01-05T08:00:00", column("day", "Datetime(time_unit='us')"))).toBe("2026-01-05 08:00:00");
});

it("says what a total is when it is no sum", () => {
  const sold = column("sold", "Int64", 200);
  expect(totalText(total("sold", 200), sold)).toBe("100.0%");
  expect(totalText(total("sold", 7, "count"), sold)).toBe("7 rows");
  expect(totalText(total("price", 3.25, "mean"), column("price"))).toBe("mean 3.25");
  expect(totalText(total("shop", 3, "distinct"), column("shop", "String"))).toBe("3 different");
  expect(totalText(total("price", null), column("price"))).toBe("–");
});

it("puts the word for a total below the first column without one", () => {
  expect(labelAt(answer.columns, answer.totals)).toBe(0);
  expect(labelAt(answer.columns, [total("shop", 2, "distinct")])).toBe(1);
  expect(labelAt([column("sold")], [total("sold", 1)])).toBe(-1);
});

it("tells that the numbers below count more rows than there are to see", () => {
  expect(tableNote(answer)).toBe("2 of 7 rows · totals and shares count all of them");
  expect(tableNote({ ...answer, total: 2 })).toBe("2 rows");
  expect(tableNote({ ...answer, totals: [], columns: [column("sold")] })).toBe("2 of 7 rows");
});

it("shows only what an edited table still asks for, and says when something is missing", () => {
  expect(answerFit(item, answer)).toEqual({ table: answer, missing: false });
  const plain = answerFit({ type: "table", dataset: "sales" }, answer);
  expect(plain.missing).toBe(false);
  expect([plain.table.totals, plain.table.subtotals, plain.table.columns[1]?.whole]).toEqual([[], [], null]);
  const missing = (change: Partial<ReportItem>) => answerFit({ ...item, ...change }, answer).missing;
  expect(missing({ totals: [{ column: "sold", measure: "max" }] })).toBe(true);
  expect(missing({ shares: ["sold", "price"] })).toBe(true);
  expect(missing({ subtotals: "price" })).toBe(true);
  expect(missing({ colors: [{ column: "sold" }] })).toBe(false);
});

it("colors a cell by the first rule that fits, and otherwise by its place on the scale", () => {
  const paint = painter(
    [
      { column: "sold", color: "blue" },
      { column: "sold", op: "lt", value: 0, color: "red" },
      { column: "sold", op: "le", value: 10, color: "yellow" },
      { column: "price", color: "green" },
    ],
    column("sold"),
    [-5, 10, 20, 40, null],
  );
  expect([-5, 10, 20, 40, null].map((cell) => paint?.(cell))).toEqual([
    { color: "red" },
    { color: "yellow" },
    { color: "blue", part: 25 / 45 },
    { color: "blue", part: 1 },
    null,
  ]);
  expect(painter([{ column: "price", color: "green" }], column("sold"), [1])).toBeNull();
  // One number is the highest of all.
  expect(painter([{ column: "sold", color: "green" }], column("sold"), [3, 3])?.(3)).toEqual({
    color: "green",
    part: 1,
  });
});

it("compares what the column shows: shares, texts, times and yes or no", () => {
  const fits = (op: "lt" | "eq" | "ne" | "ge", value: string | number, type: string, cell: unknown, whole?: number) =>
    painter([{ column: "a", op, value, color: "red" }], column("a", type, whole ?? null), [cell])?.(cell) !== null;
  expect(fits("lt", 0.1, "Int64", 5, 100)).toBe(true);
  expect(fits("lt", 0.1, "Int64", 5)).toBe(false);
  expect(fits("eq", "failed", "String", "failed")).toBe(true);
  expect(fits("eq", "True", "Boolean", true)).toBe(true);
  expect(fits("ge", "2026-01-05", "Date", "2026-01-05")).toBe(true);
  expect(fits("lt", "2026-01-05 09:00", "Datetime(time_unit='us')", "2026-01-05T08:00:00")).toBe(true);
  expect(fits("eq", "2026-01-05", "Datetime(time_zone='UTC')", "2026-01-05T00:00:00Z")).toBe(true);
  // As in a filter, what is missing is not equal to anything.
  expect(fits("ne", 3, "Int64", null)).toBe(true);
  expect(fits("lt", 3, "Int64", null)).toBe(false);
});

it("reads a number out of a cell", () => {
  expect(["12.5", 3, null, "", {}, "x"].map((cell) => numberOf(cell))).toEqual([12.5, 3, null, null, null, null]);
});
