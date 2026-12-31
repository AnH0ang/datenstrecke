import { expect, test } from "vitest";

import { columnSteps, valueSteps } from "./column-steps";

const filters = (...of: Parameters<typeof valueSteps>) => valueSteps(...of).flatMap((item) => item.op.filter ?? []);

test("a value is written the way its type needs it", () => {
  expect(filters("plan", "String", "it's")).toEqual(["plan = 'it''s'", "plan IS DISTINCT FROM 'it''s'"]);
  expect(filters("amount", "Float64", 1.5)).toEqual([
    "amount = 1.5",
    "amount IS DISTINCT FROM 1.5",
    "amount >= 1.5",
    "amount <= 1.5",
  ]);
  expect(filters("day", "Date", "2026-12-27")[2]).toBe("day >= DATE '2026-12-27'");
  expect(filters("ts", "Datetime(time_unit='us', time_zone='UTC')", "2026-12-27 10:00:00")[0]).toBe(
    "CAST(ts AS DATE) = DATE '2026-12-27'",
  );
  expect(filters("paid", "Boolean", false)).toEqual(["NOT paid", "paid IS NOT FALSE"]);
  expect(valueSteps("plan", "String", null)[0]?.op).toEqual({ drop_nulls: ["plan"] });
});

test("what an expression cannot name offers nothing", () => {
  expect(valueSteps("tags", "List(String)", '["a"]')).toEqual([]);
  expect(valueSteps("id", "Int64", 2 ** 60)).toEqual([]);
  expect(valueSteps("ts", "Datetime(time_unit='us', time_zone='Asia/Tokyo')", "2026-12-27 10:00:00")).toEqual([]);
});

test("a column offers what fits its type", () => {
  const titles = (type: string) => columnSteps("spend", type).map((item) => item.title);
  expect(titles("String")).toContain("Parse dates");
  expect(titles("Float64")).toContain("Sort into bins");
  expect(titles("Date")).toContain("Take its parts");
  expect(titles("Datetime(time_unit='us', time_zone=None)")).toContain("Move it");
  expect(titles("List(String)")).toContain("Take from the lists");
  expect(titles("Boolean")).not.toContain("Round");
});
