import { describe, expect, test } from "vitest";

import type { Grid } from "@/shared/lib/arrow";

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
