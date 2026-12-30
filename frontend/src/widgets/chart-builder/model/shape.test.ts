import { expect, test } from "vitest";

import type { ChartCreateOutput } from "@/shared/api";

import { barsOf, boxesOf, cellsOf, dotsOf, logAxis, placeLabel, trendOf } from "./shape";
import { specFit, specMissing, specPair, specRead, specResult, specStart, specTitle } from "./spec";

const EMPTY: ChartCreateOutput = {
  axis: "category",
  places: [],
  step: null,
  every: "",
  row_axis: null,
  series: [""],
  points: [],
  rows: 0,
  drawn: null,
  left_out: 0,
};
const point = (x: unknown, y: number | null, more = {}) => ({
  x,
  y,
  series: "",
  row: null,
  low: null,
  q25: null,
  q75: null,
  high: null,
  ...more,
});

test("a place without rows counts as 0 and has no mean", () => {
  const answer = { ...EMPTY, places: ["a", "b"], points: [point("a", 3)] };
  expect(barsOf(answer, { kind: "bar", x: "k" })).toEqual([
    { label: "a", s0: 3 },
    { label: "b", s0: 0 },
  ]);
  expect(barsOf(answer, { kind: "bar", x: "k", y: "n", measure: "mean" })[1]).toEqual({ label: "b", s0: null });
});

test("every series has a key of its own, whatever its name is", () => {
  const points = [point("a", 1, { series: "x y" }), point("a", 2, { series: "Other" })];
  const answer = { ...EMPTY, places: ["a"], series: ["x y", "Other"], points };
  expect(barsOf(answer, { kind: "bar", x: "k", color: "c" })).toEqual([{ label: "a", s0: 1, s1: 2 }]);
});

test("places are written by what they are", () => {
  expect(placeLabel(100, { axis: "number", step: 50, every: "" })).toBe("100 to 150");
  expect(placeLabel(5, { axis: "number", step: null, every: "" })).toBe("5");
  expect(placeLabel("2026-04-01", { axis: "time", step: null, every: "quarter" })).toBe("Q2 2026");
  // The hour is the one in the data, wherever the browser is.
  expect(placeLabel("2026-04-01T14:00:00+09:00", { axis: "time", step: null, every: "hour" })).toBe("1 Apr, 14:00");
});

test("boxes without values are left out", () => {
  const full = point("a", 3, { low: 1, q25: 2, q75: 4, high: 5 });
  const found = boxesOf({ ...EMPTY, places: ["a", "b"], points: [full] });
  expect(found).toEqual([{ label: "a", range: [1, 5], low: 1, q25: 2, median: 3, q75: 4, high: 5 }]);
});

test("a heat map has a cell for each pair of places", () => {
  const down = { axis: "number" as const, places: [0, 5], step: 5, every: "", left_out: 0 };
  const points = [point("a", 3, { row: 5 }), point("b", 1, { row: 0 })];
  expect(cellsOf({ ...EMPTY, places: ["a", "b"], row_axis: down, points })).toEqual({
    columns: ["a", "b"],
    rows: ["0 to 5", "5 to 10"],
    values: [
      [null, 1],
      [3, null],
    ],
    low: 1,
    high: 3,
  });
});

test("a logarithmic axis starts below its smallest value and has no 0", () => {
  expect(logAxis([0, 1, null, 900])).toEqual({ domain: [0.5, 1080], ticks: [1, 10, 100, 1000] });
  expect(logAxis([20, 60])).toEqual({ domain: [10, 72], ticks: [10, 20, 50] });
  expect(logAxis([0, null, -3])).toBeNull();
  const answer = { ...EMPTY, places: ["a", "b"], points: [point("a", 3)] };
  expect(barsOf(answer, { kind: "bar", x: "k", log: true })[1]).toEqual({ label: "b", s0: null });
});

test("a changed chart loses the settings that no longer fit", () => {
  const bars = { kind: "bar", x: "k", color: "c", share: true } as const;
  expect(specFit(bars)).toEqual(bars);
  expect(specFit({ ...bars, color: "" })).toEqual({ kind: "bar", x: "k", color: "" });
  expect(specFit({ ...bars, kind: "line", log: true })).toEqual({ kind: "line", x: "k", color: "c", log: true });
  const lines = { kind: "line", x: "k", references: [{ value: 3 }] } as const;
  expect(specFit({ ...lines, references: [{ value: 3 }], kind: "heatmap", row: "r" })).toEqual({
    kind: "heatmap",
    x: "k",
    row: "r",
  });
});

test("dots belong to their series", () => {
  const points = [point(1, 2, { series: "a" }), point(3, 4, { series: "b" })];
  expect(dotsOf({ ...EMPTY, axis: "number", series: ["a", "b"], points }, "b")).toEqual([{ x: 3, y: 4 }]);
});

test("a chart starts with something to see", () => {
  const columns = [
    { name: "id", type: "String" },
    { name: "amount", type: "Float64" },
  ];
  expect(specStart(columns)).toEqual({ kind: "histogram", x: "amount" });
  expect(specStart(columns.slice(0, 1))).toEqual({ kind: "bar", x: "id" });
  expect(specStart([])).toBeNull();
});

test("the result of a query starts with its numbers for each group", () => {
  const [shop, day, n] = [
    { name: "shop", type: "String" },
    { name: "day", type: "Date" },
    { name: "n", type: "UInt32" },
  ];
  expect(specResult([shop, n])).toEqual({ kind: "bar", x: "shop", y: "n", measure: "sum" });
  expect(specResult([shop, day, n])).toEqual({ kind: "line", x: "day", y: "n", measure: "sum" });
  expect(specResult([n])).toEqual({ kind: "histogram", x: "n" });
});

test("a chart from an address is read with care", () => {
  expect(specRead("x")).toBeUndefined();
  expect(specRead({ kind: "pie", x: "a" })).toBeUndefined();
  expect(specRead({ kind: "bar", x: "a", measure: "drop", bins: "9", limit: 5 })).toEqual({
    kind: "bar",
    x: "a",
    limit: 5,
  });
  expect(specRead({ kind: "figure" })).toEqual({ kind: "figure", x: "" });
  expect(specRead({ kind: "line", x: "a", log: 1, references: [{ value: 3, label: "Goal" }, { value: "4" }] })).toEqual(
    {
      kind: "line",
      x: "a",
      references: [{ value: 3, label: "Goal" }],
    },
  );
});

test("a chart says what is missing and what it shows", () => {
  expect(specMissing({ kind: "bar", x: "shop", measure: "mean" })).toBe("Choose the column for: mean");
  expect(specMissing({ kind: "scatter", x: "a" })).not.toBeNull();
  expect(specMissing({ kind: "bar", x: "shop" })).toBeNull();
  expect(specTitle({ kind: "bar", x: "shop", y: "amount", measure: "sum", color: "paid" })).toBe(
    "Sum of amount for each shop, by paid",
  );
  expect(specTitle({ kind: "line", x: "day" }, "month")).toBe("Number of rows for each month of day");
  expect(specMissing({ kind: "heatmap", x: "a" })).toBe("Choose a column for the vertical axis");
  expect(specMissing({ kind: "figure", x: "" })).toBeNull();
  expect(specTitle({ kind: "heatmap", x: "hour", row: "weekday" })).toBe("Number of rows for each hour and weekday");
  expect(specTitle({ kind: "bar", x: "a", color: "b", share: true })).toBe(
    "Share of the number of rows for each a, by b",
  );
});

test("two columns have the chart that fits their types", () => {
  const [n, m] = [
    { name: "n", type: "Int64" },
    { name: "m", type: "Float64" },
  ];
  const [word, flag] = [
    { name: "word", type: "String" },
    { name: "flag", type: "Boolean" },
  ];
  const day = { name: "day", type: "Date" };
  expect(specPair(n, m)).toEqual({ kind: "scatter", x: "n", y: "m" });
  expect(specPair(n, flag)).toEqual({ kind: "box", x: "flag", y: "n" });
  expect(specPair(word, flag)).toEqual({ kind: "bar", x: "word", color: "flag" });
  expect(specPair(n, day)).toEqual({ kind: "line", x: "day", y: "n", measure: "mean" });
  expect(specPair(flag, day)).toEqual({ kind: "bar", x: "day", color: "flag" });
});

test("a trend compares the last period with the one before", () => {
  const spec = { kind: "figure", x: "", trend: "day", y: "amount", measure: "sum" } as const;
  const point = { series: "", row: null, low: null, q25: null, q75: null, high: null };
  const answer = {
    axis: "time" as const,
    places: ["2026-01-01", "2026-02-01", "2026-03-01"],
    step: null,
    every: "month",
    row_axis: null,
    series: [""],
    points: [
      { ...point, x: "2026-01-01", y: 10 },
      { ...point, x: "2026-02-01", y: 40 },
      { ...point, x: "2026-03-01", y: 30 },
    ],
    rows: 3,
    drawn: null,
    left_out: 0,
  };
  const trend = { value: 30, period: "Mar 2026", change: -0.25, before: "Feb 2026", values: [10, 40, 30] };
  expect(trendOf(answer, spec)).toEqual(trend);
  // A period without rows adds up to 0, and nothing is a part of 0.
  const gap = { ...answer, points: [{ ...point, x: "2026-03-01", y: 30 }] };
  expect(trendOf(gap, spec)).toMatchObject({ value: 30, change: null, values: [0, 0, 30] });
  expect(trendOf(gap, { ...spec, measure: "mean" }).values).toEqual([null, null, 30]);
  expect(trendOf(answer, { kind: "figure", x: "" })).toMatchObject({ value: 10, period: "", values: [] });
});
