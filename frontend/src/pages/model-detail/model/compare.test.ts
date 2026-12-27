import { describe, expect, it } from "vitest";

import { bestOf } from "./compare";
import { madeOf } from "./estimators";

describe("the best of several versions", () => {
  it("has the highest value, or the lowest of a loss", () => {
    expect(bestOf([0.7, 0.9, undefined], false)).toBe(0.9);
    expect(bestOf([0.7, 0.9, undefined], true)).toBe(0.7);
  });

  it("does not exist when all are the same, or when there is only one", () => {
    expect(bestOf([0.7, 0.7001], false)).toBeNull();
    expect(bestOf([0.7, undefined], false)).toBeNull();
  });
});

describe("what a version is made of", () => {
  it("is a class, a function, or a number of estimators", () => {
    expect(madeOf({ estimators: ["sklearn.linear_model.Ridge"] })).toBe("Ridge");
    expect(madeOf({ estimators: ["steps.models:fit_churn"] })).toBe("fit_churn");
    expect(madeOf({ estimators: ["a.B", "c.D"] })).toBe("2 estimators together");
    expect(madeOf({ estimators: [] })).toBe("–");
  });
});
