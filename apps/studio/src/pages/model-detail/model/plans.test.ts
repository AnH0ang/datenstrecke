import { expect, test } from "vitest";

import { isValid, type Known, planRepeat, planSet, plansChanged, plansOf, plansSent } from "./plans";

const column = (name: string, type: string, values: unknown[]): Known => ({
  name,
  type,
  values: values as Known["values"],
  assumed: false,
  choices: [],
});
const known = [
  column("offer", "Boolean", [false, true]),
  column("rain", "Float64", [1.123456789, 2]),
  column("event", "String", [null, "fair"]),
];

test("only what somebody changed is sent, and the rest of the column as exact as it was", () => {
  const plans = plansOf(known);
  expect(plans).toEqual({ offer: ["false", "true"], rain: ["1.12346", "2"], event: ["", "fair"] });
  expect(plansChanged(known, plans)).toEqual([]);
  const next = planSet(planSet(plans, "rain", 1, "0"), "offer", 0, "true");
  expect(plansChanged(known, next)).toEqual(["offer", "rain"]);
  expect(plansSent(known, next)).toEqual({ offer: [true, true], rain: [1.123456789, 0] });
  expect(plansSent(known, planSet(plans, "event", 1, " "))).toEqual({ event: [null, null] });
});

test("the first value can stand for all", () => {
  expect(planRepeat(plansOf(known), "offer").offer).toEqual(["false", "false"]);
});

test("a number has to be one", () => {
  const whole = { type: "Int64" };
  expect([isValid(whole, "3"), isValid(whole, "3.5"), isValid(whole, "x"), isValid(whole, "")]).toEqual([
    true,
    false,
    false,
    true,
  ]);
  expect([isValid({ type: "Float64" }, "3.5"), isValid({ type: "String" }, "x")]).toEqual([true, true]);
});
