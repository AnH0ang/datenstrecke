import { expect, test } from "vitest";

import type { ChartCreateOutput } from "@/shared/api";

import { barsOf, boxesOf, dotsOf, placeLabel } from "./shape";
import { specMissing, specPair, specRead, specResult, specStart, specTitle } from "./spec";

const EMPTY: ChartCreateOutput = {
  axis: "category",
  places: [],
  step: null,
  every: "",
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
});

test("a chart says what is missing and what it shows", () => {
  expect(specMissing({ kind: "bar", x: "shop", measure: "mean" })).toBe("Choose the column for: mean");
  expect(specMissing({ kind: "scatter", x: "a" })).not.toBeNull();
  expect(specMissing({ kind: "bar", x: "shop" })).toBeNull();
  expect(specTitle({ kind: "bar", x: "shop", y: "amount", measure: "sum", color: "paid" })).toBe(
    "Sum of amount for each shop, by paid",
  );
  expect(specTitle({ kind: "line", x: "day" }, "month")).toBe("Number of rows for each month of day");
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
