import { expect, test } from "vitest";

import { paramsFind } from "./address";

test("finds the parameters of web addresses, the most frequent ones first", () => {
  const values = [
    { value: "https://a.de/x?id=1&utm_source=mail#top?no=1", count: 2 },
    { value: "https://a.de/?utm_source=ad&utm_source=b", count: 3 },
    { value: "https://a.de/search?just+words", count: 9 },
    { value: "https://a.de", count: 9 },
  ];
  expect(paramsFind(values)).toEqual(["utm_source", "id"]);
});
