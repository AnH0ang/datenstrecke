import { expect, test } from "vitest";

import { bindingOf, movedOf, type Shapes, sideOf, UNBOUND } from "./draft";

const REST = {
  kind: "prod",
  type: "rest",
  config: { url: "https://api.test", sign_in: "none", headers: { "X-A": 1 }, timeout: 60 },
  secrets: [],
};

test("a binding goes into the form and comes back as it was", () => {
  const side = sideOf([REST], "prod");
  expect(side.values.headers).toEqual([["X-A", "1"]]);
  expect(bindingOf(side)).toEqual({ type: "rest", ...REST.config, headers: { "X-A": "1" }, timeout: "60" });
  expect(bindingOf(sideOf([REST], "dev"))).toBeNull();
});

test("what belongs to another sign-in is not sent", () => {
  const values = { url: "https://api.test", sign_in: "bearer", token: "x", user: "left over", key: "" };
  expect(bindingOf({ ...UNBOUND, bound: true, type: "rest", values })).toEqual({
    type: "rest",
    url: "https://api.test",
    sign_in: "bearer",
    token: "x",
  });
});

const SHAPES: Shapes = {
  rest: {
    properties: {
      url: { type: "string", leads: true },
      token_url: { type: "string", leads: true, default: "" },
      headers: { type: "object", leads: true },
      timeout: { type: "integer", default: 60 },
    },
  },
};

test("a binding that leads somewhere else needs its secrets again", () => {
  const side = sideOf([{ ...REST, secrets: ["token"] }], "prod");
  const moved = (values: object) => movedOf({ ...side, values: { ...side.values, ...values } }, SHAPES);
  expect(moved({})).toBe(false);
  expect(moved({ timeout: "5", token_url: "" })).toBe(false);
  expect(movedOf({ ...side, before: { url: "a" }, values: { url: "a", headers: [] } }, SHAPES)).toBe(false);
  expect(moved({ url: "https://other.test" })).toBe(true);
  expect(moved({ headers: [["Host", "other.test"]] })).toBe(true);
  expect(movedOf({ ...side, secrets: [], values: {} }, SHAPES)).toBe(false);
});

test("the secret of another sign-in is given up", () => {
  const side = sideOf([{ ...REST, config: { ...REST.config, sign_in: "bearer" }, secrets: ["key", "token"] }], "prod");
  expect(bindingOf(side)).toMatchObject({ key: "" });
  expect(bindingOf(side)).not.toHaveProperty("token");
});

test("a shared connection is only named", () => {
  const side = sideOf([{ ...REST, shared: "crm" }], "prod");
  expect(side.values).toEqual({});
  expect(bindingOf(side)).toEqual({ shared: "crm" });
});
