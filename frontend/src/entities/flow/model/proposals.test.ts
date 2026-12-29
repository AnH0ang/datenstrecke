import { expect, test } from "vitest";

import { proposalsLeft } from "./proposals";

const proposal = (check: Record<string, unknown>, title = "") => ({ title, reason: "", check });
const PROPOSALS = [
  proposal({ unique: ["id"] }),
  proposal({ not_null: ["id", "day", "plan"] }, "No nulls in id, day, plan"),
  proposal({ accepted_values: { plan: ["free", "pro"] } }),
  proposal({ usual: { name: "rows" }, severity: "warn" }),
  proposal({ statistic: { column: "amount", name: "min", min: 0 } }),
];

test("without a check, every suggestion is there", () => {
  expect(proposalsLeft(PROPOSALS, [])).toEqual(PROPOSALS);
});

test("what a check covers is not suggested again", () => {
  const checks = [
    { unique: ["id", "day"] },
    { severity: "warn", accepted_values: { plan: ["free"] } },
    { usual: { name: "mean", column: "amount" } },
    { statistic: { column: "amount", name: "min", min: 5 } },
  ];
  expect(proposalsLeft(PROPOSALS, checks).map((item) => Object.keys(item.check)[0])).toEqual(["not_null", "usual"]);
});

test("a suggestion for several columns keeps the ones that are left", () => {
  const [, left] = proposalsLeft(PROPOSALS, [{ not_null: ["id"], tolerance: { rows: 1 } }, { not_null: ["plan"] }]);
  expect(left).toMatchObject({ title: "No nulls in day", check: { not_null: ["day"] } });
  expect(proposalsLeft(PROPOSALS, [{ not_null: ["id", "day", "plan"] }]).map((item) => item.title)).not.toContain(
    "No nulls in id, day, plan",
  );
});
