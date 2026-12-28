import { expect, it } from "vitest";

import { type Input, rowOf, rowUsual, valuesOf } from "./values";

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
  const usual = rowUsual(inputs);
  const values = valuesOf(inputs, usual);
  expect(values).toEqual({ age: "41", plan: "basic", vip: "false" });
  expect(rowOf(inputs, values, usual)).toEqual({ age: 41, plan: "basic", vip: false });
});

it("shows six digits, and sends all of them as long as nobody changes the number", () => {
  const hours = [input("hour", "Float64", 21.616666666666667)];
  const values = valuesOf(hours, rowUsual(hours));
  expect(values).toEqual({ hour: "21.6167" });
  expect(rowOf(hours, values, rowUsual(hours))).toEqual({ hour: 21.616666666666667 });
  expect(rowOf(hours, { hour: "21.6" }, rowUsual(hours))).toEqual({ hour: 21.6 });
});

it("shows a date in the form that its field takes", () => {
  const dates = [input("day", "Date", "2026-12-28"), input("at", "Datetime(time_unit='us', time_zone='UTC')", null)];
  expect(valuesOf(dates, rowUsual(dates))).toEqual({ day: "2026-12-28", at: "" });
  const values = valuesOf(dates, { day: "2026-01-02", at: "2026-01-02T09:30:15+00:00" });
  expect(values).toEqual({ day: "2026-01-02", at: "2026-01-02T09:30" });
  expect(rowOf(dates, values, {})).toEqual(values);
});

it("keeps a missing value apart from zero and from false", () => {
  const row = { age: 0, plan: null };
  expect(rowOf(inputs, valuesOf(inputs, row), row)).toEqual({ age: 0, plan: null, vip: null });
  // The server says what is wrong with it, and names the column.
  expect(rowOf(inputs, { age: "old" }, row).age).toBe("old");
});
