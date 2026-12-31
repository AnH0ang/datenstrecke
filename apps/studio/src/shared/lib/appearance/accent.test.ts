import { expect, test } from "vitest";

import { hexTyped, luminance, readable } from "./accent";

/** The brightest ink there is: the one of the default palette. */
const INK = "#000f1e";
const contrast = (hex: string) => (luminance(hex) + 0.05) / (luminance(INK) + 0.05);

test("a colour counts once it is complete", () => {
  expect(hexTyped("#4DA2FF")).toBe("#4da2ff");
  expect(hexTyped(" 4da2ff ")).toBe("#4da2ff");
  expect(hexTyped("#4da2f")).toBeNull();
  expect(hexTyped("blue")).toBeNull();
});

test("a bright accent stays as it is", () => {
  expect(readable("#4da2ff")).toBe("#4da2ff");
  expect(readable("#ffffff")).toBe("#ffffff");
});

test.each(["#000000", "#0000ff", "#7a0019", "#123456"])("dark text can be read on what becomes of %s", (hex) => {
  expect(contrast(hex)).toBeLessThan(4.5);
  expect(contrast(readable(hex))).toBeGreaterThanOrEqual(4.5);
});
