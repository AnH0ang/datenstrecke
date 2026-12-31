import { expect, test } from "vitest";

import { driftBounds, measureSet } from "./drift";

test("another measure takes the usual bounds, because the old ones were on another scale", () => {
  const check = { against: "m", max_psi: 0.4, warn: 0.3, bounds: { x: { max: 1 } } };
  const other = measureSet(check, "jensen_shannon");
  expect(other).toEqual({ against: "m", bounds: { x: { max: 1 } }, measure: "jensen_shannon" });
  expect(measureSet({ ...other, max: 0.3 }, "psi")).toEqual({ against: "m", bounds: { x: { max: 1 } }, max_psi: 0.2 });
});

test("a column without settings of its own can be there while somebody types", () => {
  expect(driftBounds({ x: null, y: { max: 1 } })).toEqual([
    ["x", {}],
    ["y", { max: 1 }],
  ]);
  expect(driftBounds(undefined)).toEqual([]);
});
