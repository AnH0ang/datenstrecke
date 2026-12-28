import { describe, expect, test } from "vitest";

import type { CheckMeasure } from "@/shared/api";

import { axisOf, boundsText, expectedOf, hasRows, isMeasured, ticksOf, valueText } from "./checks";

const NONE = { min: null, max: null, warn_min: null, warn_max: null };
const result = (values: Partial<CheckMeasure>): CheckMeasure => ({
  node: "orders",
  index: 0,
  type: "row_count",
  label: "",
  severity: "error",
  status: "failed",
  detail: "",
  value: 1,
  bounds: NONE,
  fingerprint: "f",
  run: null,
  created_at: "2026-12-26T10:00:00Z",
  ...values,
});

test("only what judges single rows can show them", () => {
  expect(hasRows(result({ type: "share" }))).toBe(true);
  expect(hasRows(result({ type: "row_count" }))).toBe(false);
  const judged = (detail: string) => hasRows(result({ type: "statistic", detail }));
  expect(judged("min of amount is -1, expected at least 0")).toBe(true);
  expect(judged("min of amount is 9, expected at most 5")).toBe(false);
  expect(judged("max of amount is 9, expected at most 5")).toBe(true);
  expect(judged("mean of amount is 9, expected at most 5")).toBe(false);
  // A tolerance lets rows through that somebody may want to see.
  expect(hasRows(result({ type: "not_null", status: "passed", value: 0.01 }))).toBe(true);
  expect(hasRows(result({ type: "not_null", status: "passed", value: 0 }))).toBe(false);
});

test("a share is written in percent", () => {
  expect(valueText(result({ type: "not_null", value: 0.0128, bounds: { ...NONE, max: 0.05 } }))).toBe("1.28%");
  expect(valueText(result({ type: "not_null", value: 12, bounds: { ...NONE, max: 50 } }))).toBe("12");
  expect(valueText(undefined)).toBe("–");
});

test("a failure never looks like a pass", () => {
  const near = result({ type: "share", value: 0.9498, bounds: { ...NONE, min: 0.95 } });
  expect(valueText(near)).toBe("94.98%");
  expect(boundsText(near, [0, 1])?.expected).toBe("at least 95%");
  // The rows cannot have more digits, but the bound can.
  const learned = result({ value: 1380, bounds: { ...NONE, min: 1380.4 } });
  expect([valueText(learned), boundsText(learned, [0, 2000])?.expected]).toEqual(["1,380", "at least 1,380.4"]);
  expect(valueText({ ...near, status: "passed", value: 0.9503 })).toBe("95%");
});

test("an age is written as in the text of its result", () => {
  const old = result({ type: "freshness", value: 3.5, bounds: { ...NONE, max: 4, warn_max: 3 } });
  expect(valueText(old)).toBe("2.5 days");
  expect(boundsText(old, [0, 5])).toEqual({ expected: "at most 2 days", fails: "above 3 days" });
  expect(valueText({ ...old, value: 0.2 })).toBe("0 days");
  expect(valueText({ ...old, value: 4.01 })).toBe("3.01 days");
});

test("a line needs two values and something to compare them with", () => {
  const bounded = result({ type: "not_null", bounds: { ...NONE, max: 0.1 } });
  expect(isMeasured([bounded, bounded])).toBe(true);
  expect(isMeasured([bounded])).toBe(false);
  expect(isMeasured([result({ type: "unique" }), result({ type: "unique" })])).toBe(false);
  // From before a result kept its bounds.
  expect(isMeasured([result({}), result({})])).toBe(true);
});

describe("bounds", () => {
  test("in words", () => {
    const text = (bounds: Partial<CheckMeasure["bounds"]>, type = "row_count", axis: [number, number] = [0, 5000]) =>
      boundsText(result({ type, status: "passed", bounds: { ...NONE, ...bounds } }), axis);
    expect(text({})).toBeNull();
    expect(text({ min: 10, max: 2000 })).toEqual({ expected: "10 to 2,000", fails: "" });
    expect(text({ min: 10, max: 2000, warn_min: 12.5 })).toEqual({
      expected: "12.5 to 2,000",
      fails: "below 10 or above 2,000",
    });
    expect(text({ min: 0.7 })?.expected).toBe("at least 0.7");
    expect(text({ max: 0.05, warn_max: 0.0125 }, "not_null")).toEqual({
      expected: "at most 1.25%",
      fails: "above 5%",
    });
    expect(text({ max: 20 }, "not_null")?.expected).toBe("at most 20");
    // What has no line in the chart is not in its legend.
    expect(text({ min: 10, max: 2000, warn_min: 12.5 }, "row_count", [5, 100])?.fails).toBe("below 10");
    expect(text({ min: 10, warn_min: 12.5 }, "row_count", [50, 100])?.fails).toBe("");
    // The change against the current version can be further away than a fixed bound.
    expect(text({ min: 0.5, warn_min: 0.35 }, "metric")?.expected).toBe("at least 0.5");
  });

  test("give a range that ends where the axis ends", () => {
    expect(expectedOf(NONE, [0, 10])).toBeNull();
    expect(expectedOf({ ...NONE, min: 2 }, [0, 10])).toEqual([2, 10]);
    expect(expectedOf({ ...NONE, min: -50, max: 9, warn_max: 7 }, [0, 10])).toEqual([0, 7]);
  });

  test("are on the axis only when they are near", () => {
    const points = [100, 110].map((value) => ({ value, bounds: { ...NONE, min: 1, max: 120 } }));
    const [low, high] = axisOf(points);
    expect(low).toBeGreaterThan(90);
    expect(low).toBeLessThan(100);
    expect(high).toBeGreaterThan(120);
    // Of a bound that was learned, the newest one counts.
    const learned = [90, null, 1].map((min) => ({ value: 100, bounds: { ...NONE, min } }));
    expect(axisOf(learned)[0]).toBeGreaterThan(90);
    // One value that never changes still has some room around it.
    const [bottom, top] = axisOf([{ value: 0, bounds: NONE }]);
    expect(bottom).toBeLessThan(0);
    expect(top).toBeGreaterThan(0);
  });
});

test("an axis has round numbers", () => {
  expect(ticksOf([0.7436, 0.8361])).toEqual([0.76, 0.78, 0.8, 0.82]);
  expect(ticksOf([-3, 12])).toEqual([0, 5, 10]);
  expect(ticksOf([0.08, 0.42])).toEqual([0.1, 0.2, 0.3, 0.4]);
});
