import { expect, test } from "vitest";

import { metricFirst, metricNames, type QualityBuild, qualityLine, trendOf } from "./quality";

const build = (day: number, version: string, mae: number, values: Partial<QualityBuild> = {}): QualityBuild => ({
  fingerprint: `f${day}`,
  built_at: `2026-12-0${day}T10:00:00Z`,
  status: "passed",
  rows: 1200,
  version,
  kept: true,
  metrics: { rmse: mae * 2, mae },
  minimized: ["rmse", "mae"],
  bounds: [],
  ...values,
});
const bound = { metric: "mae", status: "passed", severity: "error", detail: "", min: null, warn_min: null } as const;

test("the metric that a check judges is shown first", () => {
  const builds = [build(1, "1", 1, { metrics: { cost: 4 } }), build(2, "1", 1)];
  expect(metricNames(builds)).toEqual(["rmse", "mae", "cost"]);
  expect(metricFirst(builds, "mae")).toBe("mae");
  expect(metricFirst(builds, "unknown")).toBe("rmse");
  expect(metricFirst([build(1, "1", 1, { bounds: [{ ...bound, max: 5, warn_max: null }] })], "rmse")).toBe("mae");
});

test("of two checks for one metric the closer bound counts", () => {
  const checks = [
    { ...bound, max: 5, warn_max: 3 },
    { ...bound, max: 4, warn_max: null, status: "failed" as const },
  ];
  const [point] = qualityLine([build(1, "2", 4.5, { bounds: checks })], "mae");
  expect(point).toMatchObject({ status: "failed", bounds: { min: null, max: 4, warn_max: 3 } });
  expect(point?.detail).toBe("Version 2, on 1,200 rows");
  expect(qualityLine([build(1, "2", 1)], "f1")).toEqual([]);
});

test("a model is compared with what its own version could do at first", () => {
  const builds = [build(1, "1", 9), build(2, "2", 1), build(3, "2", 1.5)];
  expect(trendOf(builds, "mae")).toEqual({
    now: 1.5,
    before: 1,
    since: "2026-12-02T10:00:00Z",
    worse: true,
    same: false,
  });
  expect(trendOf(builds.slice(0, 2), "mae")).toBeNull();
  expect(trendOf([build(1, "1", 1), build(2, "1", 1.001)], "mae")?.same).toBe(true);
});
