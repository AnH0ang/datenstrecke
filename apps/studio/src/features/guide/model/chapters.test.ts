import { expect, test } from "vitest";

import { chapterNext, CHAPTERS } from "./chapters";

const every = () => true;

test("no chapter has more than four steps, and each one has an id of its own", () => {
  expect(CHAPTERS.filter(({ steps }) => !steps.length || steps.length > 4)).toEqual([]);
  expect(new Set(CHAPTERS.map(({ id }) => id)).size).toBe(CHAPTERS.length);
});

test("a project without a dataset, a model or a report shows the lists", () => {
  const pages = CHAPTERS.flatMap(({ steps }) => steps.map((step) => step.place({}).page));
  expect(pages.filter((page) => page.includes("undefined"))).toEqual([]);
  expect(pages).toEqual(expect.arrayContaining(["/datasets", "/models", "/reports"]));
});

test("the next chapter is the first one that is left", () => {
  expect(chapterNext("flow", ["flow"], every)?.id).toBe("data");
  expect(chapterNext("flow", ["flow", "data"], every)?.id).toBe("model");
  // Before the first build there is no data to look into.
  expect(chapterNext("flow", ["flow"], ({ built }) => !built)?.id).toBe("changes");
});

test("after the last chapter come the ones that were left out", () => {
  expect(chapterNext("triggers", ["flow", "triggers"], every)?.id).toBe("data");
  expect(
    chapterNext(
      "triggers",
      CHAPTERS.map(({ id }) => id),
      every,
    ),
  ).toBeUndefined();
});
