import { expect, test } from "vitest";

import { checksDrafted, suggestionFacts } from "./checks";

const proposal = (check: Record<string, unknown>, title = "", reason = "") => ({ title, reason, check });
const SUGGESTIONS = [
  proposal({ unique: ["id"] }, "id is unique", "A value of its own in each of 5,000 rows"),
  proposal({ not_null: ["id", "plan"] }, "No nulls in id, plan"),
  proposal({ accepted_values: { plan: ["free", "Smith Ltd"] } }, "plan is one of free, Smith Ltd"),
  proposal({ statistic: { column: "amount", name: "min", min: 0 } }),
];
const chosen = (suggestion: number, check = {}) => ({ suggestion, reason: "It matters", check });

test("a choice takes the check of the engine, with what it found", () => {
  const { drafts, problems } = checksDrafted(SUGGESTIONS, [
    chosen(1),
    chosen(2, { not_null: ["id"], severity: "warn" }),
  ]);
  expect(problems).toEqual([]);
  expect(drafts).toEqual([
    {
      title: "id is unique",
      found: "A value of its own in each of 5,000 rows",
      reason: "It matters",
      check: { unique: ["id"] },
      changed: false,
    },
    {
      title: "No nulls in id",
      found: "",
      reason: "It matters",
      check: { not_null: ["id"], severity: "warn" },
      changed: false,
    },
  ]);
});

test("a model sets bounds, and makes up no check", () => {
  const bounded = { statistic: { column: "amount", name: "min", min: 0, max: 5 } };
  expect(checksDrafted(SUGGESTIONS, [chosen(4, bounded)]).drafts[0]).toMatchObject({ check: bounded, changed: true });
  const made = [
    chosen(9),
    chosen(1, { unique: ["name"] }),
    chosen(1, { not_null: ["id"] }),
    chosen(2, { not_null: ["id", "amount"] }),
    chosen(4, { statistic: { column: "age", name: "min", min: 0 } }),
    chosen(4, { severity: "warn" }),
  ];
  expect(checksDrafted(SUGGESTIONS, made)).toMatchObject({ drafts: [], problems: { length: 6 } });
  expect(checksDrafted([undefined], [chosen(1)]).problems).toEqual(["There is no suggestion 1"]);
});

test("values of rows come from the engine, also where the model writes others", () => {
  const given = { accepted_values: { plan: ["gold"] }, tolerance: { rows: 2 } };
  expect(checksDrafted(SUGGESTIONS, [chosen(3, given)]).drafts[0]?.check).toEqual({
    accepted_values: { plan: ["free", "Smith Ltd"] },
    tolerance: { rows: 2 },
  });
});

test("a model that may not see rows reads which columns are checked, and nothing that was found in them", () => {
  const smallest = proposal({ statistic: { column: "age", name: "min", min: 0 } }, "", "The smallest value is 1");
  const usual = proposal(
    { usual: { name: "rows" }, severity: "warn" },
    "About as many rows as usual",
    "This one has 7",
  );
  expect(suggestionFacts(3, SUGGESTIONS[2]!, false)).toEqual({ number: 3, about: ["accepted_values plan"] });
  expect(suggestionFacts(5, smallest, false)).toEqual({ number: 5, about: ["statistic min age"] });
  expect(suggestionFacts(6, usual, false)).toEqual({ number: 6, about: ["usual rows"] });
  expect(suggestionFacts(5, smallest, true)).toMatchObject({
    because: "The smallest value is 1",
    check: smallest.check,
  });
});
