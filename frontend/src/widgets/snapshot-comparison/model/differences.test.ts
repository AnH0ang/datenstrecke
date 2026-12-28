import { describe, expect, test } from "vitest";

import type { ComparisonCreateOutput } from "@/shared/api";
import type { Grid } from "@/shared/lib/arrow";

import { columnsRanked, isDifferent, summary } from "./comparison";
import { differencesRead } from "./differences";

const column = (name: string, type = "Int64") => ({ name, type, numeric: type === "Int64" });

describe("rows that are different", () => {
  test("a changed cell knows its old value, and the others do not", () => {
    const grid: Grid = {
      columns: [
        column("id"),
        column("net, total"),
        column("shop", "String"),
        column("net, total__before"),
        column("shop__before", "String"),
        column("__differs", "List"),
      ],
      rows: [
        [1, 5, "Ulm", 4, "Ulm", "net, total"],
        [2, null, "Bonn", 7, null, "net, total, shop"],
        // The numbers are not the same, but the server counts them as equal.
        [3, 5, "Bonn", 5.01, "Ulm", "shop"],
      ],
    };
    const { columns, rows } = differencesRead(grid);
    expect(columns.map((item) => item.name)).toEqual(["id", "net, total", "shop"]);
    expect(rows).toEqual([
      [{ now: 1 }, { now: 5, was: 4 }, { now: "Ulm" }],
      [{ now: 2 }, { now: null, was: 7 }, { now: "Bonn", was: null }],
      [{ now: 3 }, { now: 5 }, { now: "Bonn", was: "Ulm" }],
    ]);
  });

  test("a new row has no old values, also when a column has a name like one", () => {
    const grid: Grid = { columns: [column("id"), column("day__before")], rows: [[1, 2]] };
    expect(differencesRead(grid)).toEqual({ columns: grid.columns, rows: [[{ now: 1 }, { now: 2 }]] });
  });
});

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
