import { expect, test } from "vitest";

import { brief, duration, figure } from "./format";

test("a number is rounded as the engine does", () => {
  // The same numbers are in `test_checks.py`, because the text of a check names its bounds as well.
  const numbers = [1380.5, 993.5, 993.25, 0.012345, 0.00001, 1234567.8, 100, 0, -2.5];
  const texts = ["1,381", "993.5", "993.3", "0.01235", "0.00001", "1,234,568", "100", "0", "-2.5"];
  expect(numbers.map((number) => figure(number))).toEqual(texts);
  expect([figure(1380.4, 1), figure(0.749996, 2), figure(1380, 3)]).toEqual(["1,380.4", "0.749996", "1,380"]);
});

test("a duration never has sixty of a unit", () => {
  const seconds = [0.4, 1, 59.4, 59.6, 60, 119.7, 299.6, 3599.4, 3599.6, 7169, 7199, 7200];
  const texts = ["< 1 s", "1 s", "59 s", "1 m 0 s", "1 m 0 s", "2 m 0 s", "5 m 0 s", "59 m 59 s", "1 h 0 m"];
  expect(seconds.map(duration)).toEqual([...texts, "1 h 59 m", "2 h 0 m", "2 h 0 m"]);
  expect(duration(null)).toBe("–");
});

test("cuts the digits of a number and leaves every other text alone", () => {
  expect(["21.616666666666667", "-0.123456789", "1.5", "42", "12.05.2026", "0815", "v1.23456"].map(brief)).toEqual([
    "21.62",
    "-0.1235",
    "1.5",
    "42",
    "12.05.2026",
    "0815",
    "v1.23456",
  ]);
});
