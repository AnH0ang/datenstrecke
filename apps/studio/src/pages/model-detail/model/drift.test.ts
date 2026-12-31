import { expect, test } from "vitest";

import {
  averageLine,
  buildsKept,
  columnsOf,
  columnsSort,
  type Drift,
  type DriftBuild,
  driftLine,
  measureText,
  stateOf,
  summaryOf,
  versionMarks,
} from "./drift";

const column = (name: string, value: number, status: "passed" | "warned" | "failed", max = 0.2) => ({
  name,
  measure: "psi" as const,
  value,
  max,
  warn: 0.1,
  status,
});
const build = (day: number, version: string, values: Partial<DriftBuild> = {}): DriftBuild => ({
  fingerprint: `f${day}`,
  built_at: `2026-12-0${day}T10:00:00Z`,
  status: "passed",
  rows: 10,
  version,
  kept: true,
  columns: [],
  averages: {},
  ...values,
});

test("the column that used up most of its bound comes first", () => {
  const columns = [column("a", 0.05, "passed"), column("b", 3, "failed", 2.5), column("c", 0.9, "failed")];
  expect(columnsSort(columns).map(({ name }) => name)).toEqual(["c", "b", "a"]);
  expect(summaryOf(columns)).toEqual({ state: { title: "Drifted", tone: "destructive" }, names: ["c", "b"] });
  expect(summaryOf([])).toEqual({ state: { title: "Stable", tone: "success" }, names: [] });
});

test("what the check leaves out comes last and is no reason to worry", () => {
  const columns = [
    { ...column("a", 9, "failed"), judged: false },
    { ...column("b", 0.1, "passed"), judged: true },
  ];
  const drift = { checked: true, columns } as unknown as Drift;
  expect(columnsOf(drift).map((item) => [item.name, stateOf(item).title])).toEqual([
    ["b", "Stable"],
    ["a", "Not checked"],
  ]);
  // Nobody has chosen columns, so the usual bounds count for all of them.
  expect(columnsOf({ ...drift, checked: false }).map((item) => [item.name, stateOf(item).title])).toEqual([
    ["a", "Drifted"],
    ["b", "Stable"],
  ]);
});

test("a value is told with its bounds", () => {
  expect(measureText(column("a", 0.31234, "failed"))).toBe("PSI 0.3123, drifted from 0.2 on, slightly from 0.1 on");
});

test("a column over time leaves out the builds that did not measure it", () => {
  const builds = [
    build(1, "1", { columns: [column("a", 0.15, "warned")] }),
    build(2, "1"),
    build(3, "2", { columns: [column("a", 0.5, "failed")], averages: { probability: 0.4 } }),
  ];
  expect(driftLine(builds, "a").map((item) => [item.value, item.status, item.severity, item.bounds.max])).toEqual([
    [0.15, "failed", "warn", 0.2],
    [0.5, "failed", "error", 0.2],
  ]);
  expect(averageLine(builds, "probability").map((item) => [item.value, item.detail])).toEqual([
    [0.4, "Scored by version 2"],
  ]);
});

test("a mark says where another version took over", () => {
  expect(versionMarks([build(1, "1"), build(2, "1")])).toEqual([]);
  expect(versionMarks([build(1, "1"), build(2, "2"), build(3, "2")]).map(({ label }) => label)).toEqual(["v1", "v2"]);
});

test("a build whose rows a later one has replaced cannot be looked at", () => {
  const first = build(1, "1");
  const builds = [
    first,
    build(2, "1", { kept: false }),
    build(3, "1"),
    build(4, "1", { fingerprint: first.fingerprint }),
  ];
  expect(buildsKept(builds)).toEqual([builds[3], builds[2]]);
});
