import { expect, test } from "vitest";

import { bestAt, bestSoFar, isWide, paramsOf, powersAround, short, tickFormat } from "./search";

test("the best value so far", () => {
  expect(bestSoFar([0.5, 0.7, 0.6], false)).toEqual([0.5, 0.7, 0.7]);
  expect(bestSoFar([3, 4, 2], true)).toEqual([3, 3, 2]);
  expect([bestAt([0.5, 0.7, 0.6], false), bestAt([3, 4, 2], true)]).toEqual([1, 2]);
});

test("parameters are numbers or choices", () => {
  const trials = [
    { candidate: "", params: { rate: 0.1, kind: "gini" }, value: 1 },
    { candidate: "", params: { rate: 0.2 }, value: 2 },
  ];
  expect(paramsOf(trials)).toEqual([
    { name: "rate", numeric: true },
    { name: "kind", numeric: false },
  ]);
});

test("a wide range takes a logarithmic axis", () => {
  expect([isWide([0.001, 1]), isWide([1, 5]), isWide([0, 100])]).toEqual([true, false, false]);
});

test("numbers are short", () => {
  expect([short(0.123456), short(12), short("gini"), short(true)]).toEqual(["0.123", "12", "gini", "true"]);
});

test("ticks can be told apart", () => {
  expect(tickFormat([0.8241, 0.8252])(0.8245)).toBe("0.8245");
  expect(tickFormat([0.5, 0.9])(0.6)).toBe("0.6");
  expect(tickFormat([12000, 13500])(12500)).toBe("12,500");
  expect(tickFormat([0.8, 0.8])(0.8)).toBe("0.800");
});

test("a logarithmic axis goes from one power of ten to another", () => {
  expect(powersAround([0.0021, 40])).toEqual([0.001, 0.01, 0.1, 1, 10, 100]);
  expect(powersAround([0.01, 1])).toEqual([0.01, 0.1, 1]);
});
