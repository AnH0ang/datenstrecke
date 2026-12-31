import { expect, it } from "vitest";

import { reportSearchRead } from "./search";

it("opens a report for editing or on the whole screen, and never both", () => {
  expect(reportSearchRead({ full: true, env: "prod" })).toEqual({ full: true });
  expect(reportSearchRead({ edit: true, full: true })).toEqual({ edit: true });
  expect(reportSearchRead({ full: "true", edit: 1 })).toEqual({});
});

it("keeps what a reader chose in the filters, and nothing that is no choice", () => {
  const show = [
    { column: "kind", values: ["a", 5] },
    { column: "day", low: "2026-01-01", high: 3 },
    { column: "x" },
    7,
  ];
  expect(reportSearchRead({ show, full: true })).toEqual({
    full: true,
    show: [
      { column: "kind", values: ["a"] },
      { column: "day", low: "2026-01-01", high: "3" },
    ],
  });
  expect(reportSearchRead({ show: "kind" })).toEqual({});
});
