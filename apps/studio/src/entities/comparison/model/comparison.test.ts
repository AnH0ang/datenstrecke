import { describe, expect, test } from "vitest";

import type { ComparisonCreateOutput } from "@/shared/api";

import { columnsRanked, isDifferent, summary } from "./comparison";

describe("the columns of a comparison", () => {
  const stats = { type: "Int64", nulls: 0, distinct: 3, min: 1, max: 3, mean: 2, std: 1, median: 2 };
  type Column = ComparisonCreateOutput["columns"][number];
  const same: Column = { name: "same", before: stats, after: stats, differ: 0 };
  const moved: Column = { name: "moved", before: stats, after: { ...stats, mean: 2.5 }, differ: 0 };
  const few: Column = { name: "few", before: stats, after: stats, differ: 1 };
  const many: Column = { name: "many", before: stats, after: stats, differ: 9 };
  const typed: Column = { name: "typed", before: stats, after: { ...stats, type: "Float64" }, differ: 0 };
  const fresh: Column = { name: "fresh", before: null, after: stats, differ: null };
  const gone: Column = { name: "gone", before: stats, after: null, differ: null };

  test("what matters most comes first", () => {
    const ranked = columnsRanked([same, few, many, typed, fresh, gone]);
    expect(ranked.map((item) => item.name)).toEqual(["gone", "fresh", "typed", "many", "few", "same"]);
  });

  test("new rows alone do not make a column different, unless nothing else can tell", () => {
    expect([same, moved, few, typed, fresh, gone].map((item) => isDifferent(item))).toEqual([
      false,
      false,
      true,
      true,
      true,
      true,
    ]);
    expect(isDifferent({ ...moved, differ: null })).toBe(true);
    expect(isDifferent({ ...same, differ: null })).toBe(false);
    expect(isDifferent({ ...moved, differ: null }, ["moved"])).toBe(false);
  });

  test("a line that sums it up", () => {
    const rows = { keys: ["id"], both: 9, added: 1_200, removed: 0, changed: 3 };
    const found = { before: 9, after: 10, columns: [] };
    expect(summary({ ...found, rows })).toBe("3 changed, 1,200 added");
    expect(summary({ ...found, rows: { ...rows, added: 0, changed: 0 } })).toBe("None");
    expect(summary({ ...found, rows: null })).toBe("Nothing names a row");
  });
});
