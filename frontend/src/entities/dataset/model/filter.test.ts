import { expect, test } from "vitest";

import { filterReady, filtersRead, opsOf } from "./filter";

test("a column is compared the way its type allows", () => {
  expect(opsOf("Int64")).toContain("gt");
  expect(opsOf("String")).not.toContain("gt");
  expect(opsOf("Datetime(time_unit='us', time_zone=None)")[0]).toBe("ge");
  expect(opsOf("List(String)")).toEqual(["null", "not_null"]);
});

test("a filter waits for its value", () => {
  expect(filterReady({ column: "n", op: "gt", value: "" }, "Int64")).toBe(false);
  expect(filterReady({ column: "n", op: "null", value: "" }, "Int64")).toBe(true);
  expect(filterReady({ column: "word", op: "eq", value: "" }, "String")).toBe(true);
});

test("an address with broken filters is no error", () => {
  expect(filtersRead("nope")).toEqual([]);
  expect(filtersRead([null, 3, { column: "n", op: "drop" }, { column: "n", op: "gt", value: 5 }])).toEqual([
    { column: "n", op: "gt", value: "5" },
  ]);
});
