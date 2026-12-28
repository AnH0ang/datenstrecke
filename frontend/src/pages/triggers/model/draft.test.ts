import { expect, test } from "vitest";

import { manifestSet } from "@/entities/flow";

import { type Draft, draftOf, everyText, FRESH, isReady, startText, writtenOf, type Written } from "./draft";

const PARAMS = { days: { type: "int", default: 7 }, region: { type: "string", default: "eu" } };

test.each<[string, Written, string]>([
  ["a schedule", { cron: "0 5 * * 1", timezone: "UTC", build: ["out"] }, "At 05:00, only on Monday"],
  [
    "files",
    { watch: { datasets: ["trips", "bikes"], every: "5m" }, timezone: "UTC", build: ["out"] },
    "When trips or bikes changes",
  ],
  [
    "a query",
    { watch: { connection: "crm", query: "SELECT 1", every: "1h" }, timezone: "UTC", build: ["out"] },
    "When a query on crm changes",
  ],
  ["another trigger", { after: "nightly", timezone: "UTC", build: ["out"] }, "After nightly has succeeded"],
  [
    "a call",
    { webhook: true, timezone: "UTC", build: ["out"], params: { days: 3, region: "us" } },
    "When its address is called",
  ],
])("a trigger for %s comes back from the form as it was", (_, written, text) => {
  expect(writtenOf(draftOf("t", written), PARAMS)).toEqual(written);
  expect(startText(written)).toBe(text);
});

test("what the manifest leaves out has the default of the engine", () => {
  const draft = draftOf("t", { watch: { datasets: ["trips"] }, build: ["out"] });
  expect([draft.every, draft.timezone]).toEqual(["10m", "UTC"]);
});

test("only the fields of the chosen start are written, and no empty parameter", () => {
  const draft: Draft = { ...FRESH, name: "t", start: "after", after: "nightly", timezone: "UTC", build: ["out"] };
  expect(writtenOf({ ...draft, datasets: ["trips"], params: { days: "" } }, PARAMS)).toEqual({
    after: "nightly",
    timezone: "UTC",
    build: ["out"],
  });
});

test("a draft is ready once its start has what it needs", () => {
  const draft: Draft = { ...FRESH, name: "t", build: ["out"] };
  expect(isReady(draft, PARAMS)).toBe(true);
  expect(isReady({ ...draft, cron: "at five" }, PARAMS)).toBe(false);
  expect(isReady({ ...draft, start: "watch" }, PARAMS)).toBe(false);
  expect(isReady({ ...draft, start: "watch", subject: "query", connection: "crm" }, PARAMS)).toBe(false);
  expect(isReady({ ...draft, start: "after" }, PARAMS)).toBe(false);
  expect(isReady({ ...draft, start: "webhook" }, PARAMS)).toBe(true);
  expect(isReady({ ...draft, params: { days: "many" } }, PARAMS)).toBe(false);
});

test("a new trigger reads in the manifest as people write it", () => {
  const written = { watch: { datasets: ["trips"], every: "5m" }, timezone: "UTC", build: ["out"], params: { days: 3 } };
  expect(manifestSet({ "datenstrecke.yaml": "version: 2\n" }, ["triggers", "t"], written)["datenstrecke.yaml"]).toBe(
    `version: 2
triggers:
  t:
    watch:
      datasets: [trips]
      every: 5m
    timezone: UTC
    build: [out]
    params: {days: 3}
`,
  );
});

test("an interval is said in words", () => {
  expect(["1m", "5m", "1h", "1d", "2w", "90s"].map(everyText)).toEqual([
    "Every minute",
    "Every 5 minutes",
    "Every hour",
    "Every day",
    "Every 2 weeks",
    "Every 90 seconds",
  ]);
  // Somebody can still be writing it into the manifest.
  expect(everyText("soon")).toBe("Every soon");
});
