import { expect, test } from "vitest";

import { choiceSet, choiceText, spansOf } from "./choices";

test("each column has one choice, and none when nothing is chosen", () => {
  const kind = { column: "kind", values: ["a"] };
  expect(choiceSet([kind], { column: "day", low: "2026-01-01" })).toHaveLength(2);
  expect(choiceSet([kind], { column: "kind", values: ["b"] })).toEqual([{ column: "kind", values: ["b"] }]);
  expect(choiceSet([kind], { column: "kind", values: [] })).toEqual([]);
  expect(choiceSet([kind], { column: "kind", low: "" })).toEqual([]);
});

test("a choice is told in a few words", () => {
  const choice = { kind: "choice" } as const;
  expect(choiceText(choice, undefined)).toBe("");
  expect(choiceText(choice, { column: "a", values: ["x", "y"] })).toBe("x, y");
  expect(choiceText(choice, { column: "a", values: ["x", "y", "z"] })).toBe("3 values");
  expect(choiceText({ kind: "time" }, { column: "a", low: "2026-01-01", high: "2026-02-01" })).toBe(
    "1 Jan 2026 to 1 Feb 2026",
  );
  expect(choiceText({ kind: "number" }, { column: "a", high: "5000" })).toBe("up to 5,000");
});

test("spans end with the newest day of the data, and are no longer than it", () => {
  expect(spansOf({ low: "2025-01-01", high: "2026-03-31" })).toEqual([
    { label: "Last 7 days", low: "2026-03-25" },
    { label: "Last 30 days", low: "2026-03-02" },
    { label: "Last 90 days", low: "2026-01-01" },
    { label: "Last 12 months", low: "2025-04-01" },
  ]);
  expect(spansOf({ low: "2026-03-20", high: "2026-03-31" }).map(({ label }) => label)).toEqual(["Last 7 days"]);
  expect(spansOf({ low: "", high: "" })).toEqual([]);
});
