import { expect, it } from "vitest";

import { reportSearchRead } from "./search";

it("opens a report for editing or on the whole screen, and never both", () => {
  expect(reportSearchRead({ full: true, env: "prod" })).toEqual({ full: true });
  expect(reportSearchRead({ edit: true, full: true })).toEqual({ edit: true });
  expect(reportSearchRead({ full: "true", edit: 1 })).toEqual({});
});
