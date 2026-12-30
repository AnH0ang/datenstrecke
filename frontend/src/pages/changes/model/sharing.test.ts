import { expect, test } from "vitest";

import { newlyShared } from "./sharing";

const flow = (shared: string) => `datasets:\n  totals:\n    tags: [a]\n${shared && `    shared: ${shared}\n`}`;
const file = (before: string | null, after: string | null) => [{ path: "flows/main.yaml", before, after }];

test("a branch says who gets to read something new", () => {
  expect(newlyShared(file(flow(""), flow("[finance, crm]")))).toEqual([
    { dataset: "totals", projects: ["finance", "crm"] },
  ]);
  expect(newlyShared(file(flow("[finance]"), flow("[finance, crm]")))).toEqual([
    { dataset: "totals", projects: ["crm"] },
  ]);
  expect(newlyShared(file(null, flow("true")))[0]?.projects).toEqual(["every project"]);
  expect(newlyShared(file(flow("[finance]"), flow("true")))).toHaveLength(1);
});

test("whoever could read it before is nothing new", () => {
  expect(newlyShared(file(flow("[finance, crm]"), flow("[finance]")))).toEqual([]);
  expect(newlyShared(file(flow("true"), flow("[finance]")))).toEqual([]);
  expect(newlyShared(file(flow("[finance]"), null))).toEqual([]);
});
