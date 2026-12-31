import { expect, test } from "vitest";

import { CHAPTERS, stopNext, STOPS } from "./chapters";

test("no chapter has more than four steps, and each one has an id of its own", () => {
  expect(CHAPTERS.filter(({ steps }) => !steps.length || steps.length > 4)).toEqual([]);
  expect(new Set(CHAPTERS.map(({ id }) => id)).size).toBe(CHAPTERS.length);
});

test("a project without a dataset, a model or a report shows the lists", () => {
  const pages = STOPS.map(({ step }) => step.place({}).page);
  expect(pages.filter((page) => page.includes("undefined"))).toEqual([]);
  expect(pages).toEqual(expect.arrayContaining(["/datasets", "/models", "/reports"]));
});

test("the run comes before what it builds, so that a first visit sees it at work", () => {
  const first = STOPS.findIndex(({ step }) => step.needs);
  expect(STOPS.slice(0, first).map(({ chapter }) => chapter.id)).toContain("runs");
});

test("somebody goes on with the first part that is left, and starts again after the last one", () => {
  expect(stopNext([])).toMatchObject({ chapter: { id: "flow" }, at: 0 });
  expect(stopNext(["flow", "data"])).toMatchObject({ chapter: { id: "runs" }, at: 0 });
  expect(stopNext(CHAPTERS.map(({ id }) => id))).toMatchObject({ chapter: { id: "flow" }, at: 0 });
});
