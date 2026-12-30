import { expect, test } from "vitest";

import { countries, numbersParse, takenBy } from "./forecast";

test("a column has one task only", () => {
  const value = { target: "sales", time: "day", series: ["shop"], known: ["offer"] };
  expect(takenBy(value, "observed")).toEqual(["sales", "day", "shop", "offer"]);
  expect(takenBy(value, "series")).toEqual(["sales", "day", "offer"]);
  expect(takenBy({}, "time")).toEqual([]);
});

test("numbers are read however they are written", () => {
  expect(numbersParse("7, 1 2;7")).toEqual([1, 2, 7]);
  expect(numbersParse("0, -3, 1.5, x")).toEqual([]);
  expect(numbersParse("")).toEqual([]);
});

test("countries are found by their name", () => {
  const names = Object.fromEntries(countries().map(({ code, name }) => [code, name]));
  expect(names).toMatchObject({ DE: "Germany", US: "United States", JP: "Japan" });
  expect(Object.keys(names).length).toBeGreaterThan(200);
  for (const gone of ["EU", "UN", "UK", "SU", "ZZ"]) expect(names).not.toHaveProperty(gone);
});
