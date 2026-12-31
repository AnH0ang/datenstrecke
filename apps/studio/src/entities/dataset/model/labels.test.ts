import { expect, test } from "vitest";

import { labelSearchRead, labelsFit, labelsKnown, labelsText, tagsRead } from "./labels";

const orders = { owner: "Anna", tags: ["money", "daily"], trust: "certified" };
const visits = { owner: "", tags: ["daily"], trust: "" };

test("a filter that is not set lets everything through", () => {
  expect(labelsFit(visits, {})).toBe(true);
  expect(labelsFit(orders, { owner: "Anna", tag: "money", trust: "certified" })).toBe(true);
  expect([orders, visits].filter((item) => labelsFit(item, { tag: "daily", owner: "Anna" }))).toEqual([orders]);
  expect(labelsFit(visits, { trust: "deprecated" })).toBe(false);
});

test("the address says what to show", () => {
  expect(labelSearchRead({ owner: "Anna", tag: 2026, trust: "certified" })).toEqual({
    owner: "Anna",
    tag: "2026",
    trust: "certified",
  });
  expect(labelSearchRead({ owner: 3, trust: "maybe", tab: "x" })).toEqual({});
});

test("what is in use is offered once", () => {
  expect(labelsKnown([orders, visits, orders])).toEqual({ owners: ["Anna"], tags: ["daily", "money"] });
});

test("a search finds a dataset by the kind of its label", () => {
  expect(labelsText(orders)).toBe("tag:money tag:daily owner:Anna trust:certified");
  expect(labelsText({ owner: "", tags: [], trust: "" })).toBe("");
});

test("tags are read from one field", () => {
  expect(tagsRead(" money, daily,, money ")).toEqual(["money", "daily"]);
});
