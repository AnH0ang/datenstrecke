import { expect, test } from "vitest";

import { manifestSet } from "@/entities/flow";

import { notifyOf, rulesOf } from "./rules";

const RULE = { when: ["run_failed"], to: ["team"] };
const OTHER = { when: ["run_slow"], to: ["oncall"] };

test("a manifest has no rule, one or several", () => {
  expect(rulesOf(undefined)).toEqual([]);
  expect(rulesOf(RULE)).toEqual([RULE]);
  expect(rulesOf([RULE, OTHER])).toEqual([RULE, OTHER]);
  expect(rulesOf({ when: ["run_failed"] })).toEqual([{ when: ["run_failed"], to: [] }]);
});

test("a second rule makes a list of them, and without it the first one stands alone again", () => {
  const one = { "datenstrecke.yaml": "version: 2\n\nnotify:\n  when: [run_failed]\n  to: [team]\n" };
  const two = manifestSet(one, ["notify"], notifyOf([RULE, OTHER]));
  expect(two["datenstrecke.yaml"]).toBe(
    "version: 2\n\nnotify:\n  - when: [run_failed]\n    to: [team]\n  - when: [run_slow]\n    to: [oncall]\n",
  );
  expect(manifestSet(two, ["notify"], notifyOf([RULE]))).toEqual(one);
  expect(manifestSet(one, ["notify"], notifyOf([]))["datenstrecke.yaml"]).toBe("version: 2\n");
});
