import { expect, test } from "vitest";

import { figure } from "./format";

test("a number is rounded as the engine does", () => {
  // The same numbers are in `test_checks.py`, because the text of a check names its bounds as well.
  const numbers = [1380.5, 993.5, 993.25, 0.012345, 0.00001, 1234567.8, 100, 0, -2.5];
  const texts = ["1,381", "993.5", "993.3", "0.01235", "0.00001", "1,234,568", "100", "0", "-2.5"];
  expect(numbers.map((number) => figure(number))).toEqual(texts);
  expect([figure(1380.4, 1), figure(0.749996, 2), figure(1380, 3)]).toEqual(["1,380.4", "0.749996", "1,380"]);
});
