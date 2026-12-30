import { expect, test } from "vitest";

import { changeTitle, STEPS, stepState } from "./packages";

test("a change says what it does and what it did not do", () => {
  const change = { name: "tiny", action: "set", status: "locking" } as const;
  expect(changeTitle(change, false)).toBe("Adding tiny");
  expect(changeTitle(change, true)).toBe("Changing tiny");
  expect(changeTitle({ ...change, action: "remove", status: "failed" }, true)).toBe("tiny was not removed");
});

test("the steps before the one that runs are done", () => {
  const states = (status: "queued" | "installing" | "saving") => STEPS.map((_, index) => stepState({ status }, index));
  expect(states("queued")).toEqual(["later", "later", "later"]);
  expect(states("installing")).toEqual(["done", "now", "later"]);
  expect(states("saving")).toEqual(["done", "done", "now"]);
});
