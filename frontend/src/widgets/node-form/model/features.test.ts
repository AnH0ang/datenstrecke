import { describe, expect, it } from "vitest";

import { featuresOf, featuresUse, kindsOf, partsShow, partsUsual, scalesOf, wayChange } from "./features";

const COLUMNS = [
  { name: "id", type: "Int64" },
  { name: "plan", type: "String" },
  { name: "day", type: "Date" },
  { name: "tags", type: "List(String)" },
  { name: "w", type: "Float64" },
  { name: "label", type: "Boolean" },
];
const used = (value: Record<string, unknown>) =>
  featuresOf({ target: "label", ...value }, COLUMNS)
    .filter((item) => item.used)
    .map((item) => item.name);
const use = (value: Record<string, unknown>, names: string[], on: boolean) => {
  const whole = { target: "label", ...value };
  return featuresUse(whole, featuresOf(whole, COLUMNS), names, on);
};

describe("the columns that a model learns from", () => {
  it("are all but the target, the ones that are left out and the ones with another task", () => {
    expect(used({})).toEqual(["id", "plan", "day", "tags", "w"]);
    expect(used({ exclude: ["id"], weight: "w", validation: { folds: 3, order: "day" } })).toEqual(["plan", "tags"]);
    expect(used({ features: ["w", "plan"], weight: "w" })).toEqual(["plan", "w"]);
  });

  it("say why they cannot be chosen", () => {
    const reasons = Object.fromEntries(
      featuresOf({ target: "label", weight: "w" }, COLUMNS).map((item) => [item.name, item.reason]),
    );
    expect(reasons.tags).toContain("No model learns from List(String)");
    expect(reasons.w).toContain("how much a row counts");
    expect(reasons.plan).toBeUndefined();
  });

  it("go away with their settings", () => {
    const prepare = { plan: { encode: "target" }, id: { kind: "category" } };
    expect(use({ exclude: ["w"], prepare }, ["plan"], false)).toEqual({
      exclude: ["w", "plan"],
      prepare: { id: { kind: "category" } },
    });
    expect(use({ exclude: ["w"], prepare }, ["w"], true)).toEqual({ exclude: undefined, prepare });
    expect(use({ features: ["plan"] }, ["id"], true)).toEqual({ features: ["plan", "id"], prepare: undefined });
  });

  it("are never none, because an empty list means every column", () => {
    expect(use({ features: ["plan"] }, ["plan"], false).features).toEqual(["plan"]);
    expect(use({}, ["id", "plan", "day", "tags", "w"], false).exclude).toEqual(["plan", "day", "tags", "w"]);
  });
});

describe("how a column becomes a number", () => {
  it("follows its type", () => {
    expect(kindsOf("Decimal(10, 2)")).toEqual(["number", "category"]);
    expect(kindsOf("Categorical")).toEqual(["category", "text"]);
    expect(kindsOf("Datetime(time_unit='us', time_zone=None)")).toEqual(["date"]);
    expect([kindsOf("Time"), kindsOf("List(Int64)")]).toEqual([[], []]);
  });

  it("drops what no longer fits, and is gone when nothing is left", () => {
    expect(wayChange({ missing: "constant", fill: 0, scale: "robust" }, { missing: "mean" })).toEqual({
      missing: "mean",
      scale: "robust",
    });
    expect(wayChange({ encode: "ordinal", scale: "robust" }, { encode: "native" })).toEqual({ encode: "native" });
    expect(wayChange({ encode: "ordinal", scale: "robust" }, { kind: "text" })).toEqual({ kind: "text" });
    expect(wayChange({ flag: true }, { flag: false })).toBeUndefined();
    expect(wayChange({ missing: "mean" }, { missing: "usual" })).toBeUndefined();
    expect(wayChange({ missing: "mean" }, { missing: "constant", fill: 0 })).toEqual({ missing: "constant", fill: 0 });
  });

  it("depends on the algorithm where nobody says it", () => {
    expect([true, false, undefined].map((scaled) => scalesOf(scaled)[0]?.label)).toEqual([
      "Standard",
      "As it is",
      "Standard if needed",
    ]);
    expect(partsShow(partsUsual("Date", false))).toBe("Year, Month, Day, Weekday");
    expect(partsShow(partsUsual("Datetime", true))).toBe(
      "Year, Month as a circle, Weekday as a circle, Hour as a circle",
    );
  });
});
