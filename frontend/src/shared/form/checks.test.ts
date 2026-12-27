import { describe, expect, it } from "vitest";

import { type Check, email, every, identifier, key, required, url, wholeNumber } from "./checks";

const passes = (check: Check, value: string) => check({ value }) === undefined;

describe("checks of a field", () => {
  it("leaves an empty field to required", () => {
    for (const check of [identifier, key, email, url]) expect(passes(check, "")).toBe(true);
    expect(passes(required, "")).toBe(false);
    expect(passes(required, "a")).toBe(true);
  });

  it("tells names for code from names for addresses", () => {
    expect(passes(identifier, "train_start2")).toBe(true);
    expect(passes(identifier, "ml-alerts")).toBe(false);
    expect(passes(key, "ml-alerts")).toBe(true);
    for (const name of ["2nd", "_a", "Churn", "a b", "a\nb"]) {
      expect(passes(identifier, name)).toBe(false);
      expect(passes(key, name)).toBe(false);
    }
  });

  it("wants whole addresses", () => {
    expect(passes(url, "https://github.com/acme/churn.git")).toBe(true);
    expect(passes(url, "github.com/acme/churn")).toBe(false);
    expect(passes(url, "git@github.com:acme/churn.git")).toBe(false);
    expect(passes(email, "ada@example.com")).toBe(true);
    expect(passes(email, "ada")).toBe(false);
  });

  it("wants a whole number from the smallest one on", () => {
    expect(passes(wholeNumber(1), "1")).toBe(true);
    for (const value of ["", "0", "-1", "1.5", "1e3"]) expect(passes(wholeNumber(1), value)).toBe(false);
  });

  it("reports the first problem", () => {
    const check = every(required, key);
    expect(check({ value: "" })).toBe(required({ value: "" }));
    expect(check({ value: "A" })).toBe(key({ value: "A" }));
    expect(check({ value: "a" })).toBeUndefined();
  });
});
