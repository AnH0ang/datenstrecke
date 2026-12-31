import { expect, test } from "vitest";

import type { Loss } from "@/entities/flow";
import type { ChangeGetOutput } from "@/shared/api";

import { askedOf, promisedIn } from "./contract";

const approval = { reviewer: "Pat", comment: "", commit: "a", created_at: "2026-07-01T05:00:00Z", counts: true };
const review = (values: Partial<ChangeGetOutput["review"]>) => ({
  required: false,
  missing: false,
  authors: [],
  nameless: false,
  approvals: [],
  requests: [],
  ...values,
});
const KEPT = { certified: true, readers: [], unshared: false };
const GONE = { dataset: "totals", column: "amount", before: "Float64", after: "", ...KEPT };
const contract = { breaches: [GONE], unknown: ["doubled"] };

test("a certified dataset asks for a second person, also where the project does not", () => {
  expect(askedOf(review({}), undefined)).toEqual({ required: false, missing: false, because: [] });
  expect(askedOf(review({}), { breaches: [], unknown: [] }).required).toBe(false);
  const asked = askedOf(review({}), contract);
  expect([asked.required, asked.missing]).toEqual([true, true]);
  expect(asked.because).toEqual([
    "totals loses amount",
    "nobody can tell the columns of doubled before it is built here",
  ]);
  expect(askedOf(review({ approvals: [approval] }), contract).missing).toBe(false);
  expect(askedOf(review({ approvals: [{ ...approval, counts: false }] }), contract).missing).toBe(true);
});

test("a reason names the type or the whole dataset", () => {
  const breaches = [
    { ...GONE, after: "Int64" },
    { ...GONE, dataset: "out", column: "", before: "" },
  ];
  expect(askedOf(review({}), { breaches, unknown: [] }).because).toEqual([
    "totals.amount changes from Float64 to Int64",
    "out goes away",
  ]);
});

test("a loss counts for a certified dataset further down", () => {
  const loss: Loss = {
    dataset: "orders",
    column: "amount",
    before: "Float64",
    after: "",
    whole: false,
    readers: [],
    along: [{ dataset: "totals", column: "amount", external: false }],
  };
  expect(promisedIn(loss, contract)).toEqual(["totals"]);
  expect(promisedIn({ ...loss, along: [] }, contract)).toEqual([]);
  expect(promisedIn(loss, undefined)).toEqual([]);
});

test("a reason names the projects that read the dataset", () => {
  const read = { ...GONE, certified: false, readers: ["finance", "crm"] };
  const breaches = [read, { ...read, column: "", readers: ["crm"] }, { ...read, column: "", unshared: true }];
  expect(askedOf(review({}), { breaches, unknown: [] }).because).toEqual([
    "totals loses amount, which finance and crm read",
    "totals, which crm reads, goes away",
    "totals is no longer shared with finance and crm",
  ]);
});
