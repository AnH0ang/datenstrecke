import { expect, test } from "vitest";

import type { PlanStep } from "@/shared/api";

import { planGroups } from "./plan";

const step = (output: string, values: Partial<PlanStep>): PlanStep => ({
  node: `make_${output}`,
  type: "query",
  outputs: [output],
  action: "reuse",
  reason: "already built with this definition",
  fingerprint: "abc",
  needs: [],
  settled: false,
  pool: "default",
  usual_duration: null,
  found_in: "work",
  ...values,
});

test("a snapshot comes from the branch only if the branch has it alone", () => {
  const plan = [
    step("sums", { action: "build", reason: "definition changed", found_in: "" }),
    step("features", {}),
    step("scores", { found_in: "prod", reason: "waits for an approval" }),
    step("totals", { found_in: "prod" }),
    step("activity", { settled: true, reason: "current", found_in: "prod" }),
    step("model", { action: "keep", settled: true, reason: "rebuilt only on request", found_in: "" }),
  ];
  expect(planGroups(plan, "work")).toEqual({
    builds: ["sums"],
    taken: ["features"],
    there: ["scores (waits for an approval)", "totals"],
    stays: ["activity"],
    keeps: ["model"],
  });
});
