import { expect, it } from "vitest";

import { type Input, rowOf, valuesOf } from "./values";

const input = (name: string, type: string, typical: unknown): Input => ({
  name,
  type,
  typical,
  min: null,
  max: null,
  choices: [],
});
const inputs = [input("age", "Int64", 41), input("plan", "String", "basic"), input("vip", "Boolean", false)];

it("starts with the usual row and sends what a column holds", () => {
  const values = valuesOf(inputs);
  expect(values).toEqual({ age: "41", plan: "basic", vip: "false" });
  expect(rowOf(inputs, values)).toEqual({ age: 41, plan: "basic", vip: false });
});

it("shows a date in the form that its field takes", () => {
  const dates = [input("day", "Date", "2026-12-28"), input("at", "Datetime(time_unit='us', time_zone='UTC')", null)];
  expect(valuesOf(dates)).toEqual({ day: "2026-12-28", at: "" });
  const values = valuesOf(dates, { day: "2026-01-02", at: "2026-01-02T09:30:15+00:00" });
  expect(values).toEqual({ day: "2026-01-02", at: "2026-01-02T09:30" });
  expect(rowOf(dates, values)).toEqual(values);
});

it("keeps a missing value apart from zero and from false", () => {
  expect(rowOf(inputs, valuesOf(inputs, { age: 0, plan: null }))).toEqual({ age: 0, plan: null, vip: null });
  // The server says what is wrong with it, and names the column.
  expect(rowOf(inputs, { age: "old" }).age).toBe("old");
});
