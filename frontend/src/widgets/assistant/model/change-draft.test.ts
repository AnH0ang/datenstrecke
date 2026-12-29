import { expect, test, vi } from "vitest";
import { parse } from "yaml";

import type { Impact } from "@/entities/flow";
import * as api from "@/shared/api";

import { changeFacts, lastTry } from "./change-draft";
import type { Proof } from "./proof";
import type { Try } from "./tries";

vi.mock("@/shared/api", async (load) => ({
  ...(await load<typeof api>()),
  flowFileList: () => Promise.resolve({ data: { files: [{ path: "flows/a.yaml", content: "datasets: {totals: }" }] } }),
}));

const PROOF: Proof = {
  verdict: "warned",
  built: 1,
  reused: 0,
  broken: [],
  error: "",
  passed: 2,
  checks: [
    {
      node: "totals",
      type: "freshness",
      label: "freshness: day",
      severity: "warn",
      status: "failed",
      detail: "Smith 7",
    },
  ] as never,
  testsPassed: 1,
  testsFailed: [],
  differences: [],
  same: [],
  gaps: [{ text: "This branch has no flow tests." }],
};
const tried = (values: Partial<Try>): Try => ({
  project: "shop",
  env: "work",
  commit: "c1",
  run: "r1",
  nodes: [],
  proof: PROOF,
  ...values,
});
const IMPACT = {
  losses: [
    {
      dataset: "totals",
      column: "amount",
      before: "Float64",
      after: "",
      whole: false,
      readers: [
        { node: "report", now: "reads" },
        { node: "export", now: "changed" },
      ],
      along: [],
    },
  ],
  unknown: ["scores"],
} as unknown as Impact;
const desk = { project: "shop", branch: "work", seesRows: false };

test("the last try that ended counts, and only one of this project and branch", () => {
  const tries = {
    a: tried({ commit: "c1" }),
    b: tried({ commit: "c2" }),
    c: { ...tried({ commit: "c3" }), proof: undefined } as unknown as Try,
    d: tried({ commit: "c4", project: "other" }),
    e: tried({ commit: "c5", env: "else" }),
  };
  expect(lastTry(tries, "shop", "work")?.commit).toBe("c2");
  expect(lastTry({}, "shop", "work")).toBeUndefined();
});

test("a model reads which columns go away and what the last try found, without a value of a row", async () => {
  const facts = await changeFacts(desk, {
    head: "c2",
    columns: { impact: IMPACT },
    because: ["totals loses amount"],
    tried: tried({}),
  });
  expect(parse(facts)).toMatchObject({
    columns_compared_with_prod: {
      go_away_or_change: [{ what: "totals.amount goes away", still_read_by: ["report"] }],
      not_known_for: ["scores"],
    },
    needs_an_approval_because_of_certified_datasets: ["totals loses amount"],
    last_try_on_the_branch: { note: expect.stringContaining("older version"), result: "warned", checks_passed: 2 },
  });
  expect(facts).toContain("This branch has no flow tests.");
  expect(facts).not.toMatch(/Smith|7/);
});

test("what nobody knows is said, and not left out", async () => {
  const facts = await changeFacts(desk, { head: "c2", columns: { problem: "timeout" }, because: [], tried: undefined });
  expect(parse(facts)).toEqual({
    columns_compared_with_prod: "Not compared with prod: timeout",
    last_try_on_the_branch: "Nobody has tried it in this browser",
  });
});
