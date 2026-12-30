import { expect, test } from "vitest";

import { bodyParse, bodyShow, requestWithoutBody } from "./body";

test("a body can be pasted as JSON or typed as YAML", () => {
  expect(bodyParse('{"filter": {"since": "${run.date}"}, "limit": 100}')).toEqual({
    value: { filter: { since: "${run.date}" }, limit: 100 },
  });
  expect(bodyParse("limit: 100\ntags: [a]")).toEqual({ value: { limit: 100, tags: ["a"] } });
  expect(bodyParse("  \n")).toEqual({ value: undefined });
});

test("what is no mapping says what is missing", () => {
  expect(bodyParse("[1, 2]").error).toContain("Give names with values");
  expect(bodyParse("just a text").error).toContain("Give names with values");
  expect(bodyParse('{"a": ').error).toBeTruthy();
});

test("a query of several lines keeps its lines", () => {
  const query = "query {\n  orders { id }\n}\n";
  const shown = bodyShow({ query });
  expect(shown).toBe("query: |\n  query {\n    orders { id }\n  }\n");
  expect(bodyParse(shown)).toEqual({ value: { query } });
  expect([bodyShow(undefined), bodyShow({})]).toEqual(["", ""]);
});

test("a request that becomes a GET leaves behind what only a POST can have", () => {
  const pages = { type: "number", param: "page" };
  const post = { method: "POST", path: "a", body: { b: 1 }, encoding: "form", read_only: true };
  expect(requestWithoutBody(post)).toEqual({ path: "a" });
  expect(requestWithoutBody({ ...post, pages: { ...pages, sent_in: "body" } })).toEqual({ path: "a", pages });
});
