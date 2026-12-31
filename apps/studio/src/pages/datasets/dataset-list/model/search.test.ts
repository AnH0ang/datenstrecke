import { expect, test } from "vitest";

import { datasetSearchRead } from "./search";

test("the address holds the search and the state beside the labels", () => {
  expect(datasetSearchRead({ q: "spend", state: "stale", owner: "Anna", env: "work" })).toEqual({
    q: "spend",
    state: "stale",
    owner: "Anna",
  });
  expect(datasetSearchRead({ q: 2026, state: "all" })).toEqual({ q: "2026" });
  expect(datasetSearchRead({ q: "", state: 1 })).toEqual({});
});
