import { describe, expect, it } from "vitest";

import { type Condition, conditionRead, conditionWrite, operandOf, operatorsFor, valuesPut } from "./condition";

describe("conditions", () => {
  it.each([
    "amount > 100",
    "kind = 'purchase' AND amount BETWEEN 1 AND 9.5",
    "name <> 'O''Neil' OR name IS NULL",
    "plan IN ('basic', 'pro') AND \"signup date\" IS NOT NULL",
    "plan NOT IN ('basic')",
    "ts >= ${params.start} AND ts < DATE '2026-12-31'",
    "ts > CAST('2026-12-31 10:00' AS TIMESTAMP)",
    "STRPOS(place, 'Old') > 0 AND STRPOS(place, 'New') = 0",
    "STARTS_WITH(place, 'Old') OR ENDS_WITH(place, 'e') OR REGEXP_LIKE(place, '^[A-Z]')",
    "active = TRUE AND price > cost",
    "delta = -3",
    "plan IS DISTINCT FROM 'basic' AND amount IS DISTINCT FROM 0",
    '"end" = 1',
    "CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months' AND CAST(ts AS DATE) <= ${run.date}",
    'CAST("my day" AS DATE) > ${run.date} - INTERVAL \'1 week\' AND CAST("my day" AS DATE) <= ${run.date} AND a = 1',
    "DATEDIFF('year', ts, ${run.date}) = 0 OR ts IS NULL",
    "(a = 1 OR b = 2) AND c = 3",
    "(a = 1 AND (b = 2 OR c BETWEEN 1 AND 3)) OR (d = 4 AND e = 5)",
  ])("keeps %s as it is", (sql) => {
    const read = conditionRead(sql);
    expect(read).not.toBeNull();
    expect(conditionWrite(read!)).toBe(sql);
  });

  it.each([
    ["(a = 1 OR b = 2"],
    ["NOT (a = 1 OR b = 2)"],
    ["(a = 1) > 2"],
    ["amount * 2 > 10"],
    ["LOWER(kind) = 'a'"],
    ["name LIKE 'a%b'"],
    ["amount NOT BETWEEN 1 AND 2"],
    ["amount >"],
    ["ts > ${run.date} - INTERVAL '7 days'"],
    ["CAST(ts AS DATE) > ${run.date} - INTERVAL '7 days'"],
    ["CAST(ts AS DATE) > ${run.date} - INTERVAL '7 days' AND CAST(day AS DATE) <= ${run.date}"],
    ["CAST(ts AS DATE) > ${params.start} - INTERVAL '7 days' AND CAST(ts AS DATE) <= ${params.start}"],
    ["CAST(ts AS DATE) > ${run.date} - INTERVAL '7 hours' AND CAST(ts AS DATE) <= ${run.date}"],
    ["DATEDIFF('year', ts, ${run.date}) = 1"],
    ["DATEDIFF('hour', ts, ${run.date}) = 0"],
    ["CASE WHEN a THEN b END"],
  ])("leaves %s to the expression", (sql) => {
    expect(conditionRead(sql)).toBeNull();
  });

  it("reads other ways to say the same", () => {
    const again = (sql: string) => conditionWrite(conditionRead(sql)!);
    expect(again("active and not closed")).toBe("active = TRUE AND closed = FALSE");
    expect(again("name LIKE '%x%' AND name NOT LIKE '%y%'")).toBe("STRPOS(name, 'x') > 0 AND STRPOS(name, 'y') = 0");
    expect(again("name LIKE 'x%'")).toBe("STARTS_WITH(name, 'x')");
    expect(again("a != ${ params.x }")).toBe("a <> ${params.x}");
    expect(again("a = 1 AND b = 2 OR c = 3")).toBe("(a = 1 AND b = 2) OR c = 3");
    expect(again("((a = 1)) AND (b = 2)")).toBe("a = 1 AND b = 2");
  });

  it("leaves out rows that are not finished", () => {
    const amount = { column: "amount", operator: "gt" as const };
    const terms = [
      { ...amount, values: [operandOf("5", "Int64")] },
      { ...amount, values: [] },
      { ...amount, column: "", values: [] },
      { ...amount, operator: "in" as const, values: [] },
    ];
    expect(conditionWrite({ join: "AND", terms })).toBe("amount > 5");
    expect(conditionRead("")).toEqual({ join: "AND", terms: [] });
  });

  it("leaves out groups that say nothing yet", () => {
    const row = (column: string) => ({ column, operator: "empty" as const, values: [] });
    const none = { column: "", operator: "eq" as const, values: [] };
    const group = (...terms: Condition["terms"]): Condition => ({ join: "OR", terms });
    const write = (...terms: Condition["terms"]) => conditionWrite({ join: "AND", terms });
    expect(write(row("a"), group(none))).toBe("a IS NULL");
    expect(write(row("a"), group(row("b"), none))).toBe("a IS NULL AND b IS NULL");
    expect(write(row("a"), group(row("b"), group(none, row("c"))))).toBe("a IS NULL AND (b IS NULL OR c IS NULL)");
    expect(write(group(group(none)))).toBe("");
  });

  it("waits for the number of a relative date", () => {
    const last = (text: string) =>
      conditionWrite({
        join: "AND",
        terms: [{ column: "d", operator: "last", values: [operandOf(text, "Int64"), { kind: "unit", text: "day" }] }],
      });
    expect(last("")).toBe("");
    expect(last("0")).toBe("");
    expect(last("1")).toBe("CAST(d AS DATE) > ${run.date} - INTERVAL '1 day' AND CAST(d AS DATE) <= ${run.date}");
  });

  it("waits for both ends of a range", () => {
    const range = (values: ReturnType<typeof valuesPut>) =>
      conditionWrite({ join: "AND", terms: [{ column: "amount", operator: "between", values }] });
    const upper = valuesPut([], 1, operandOf("9", "Int64"));
    expect(range(upper)).toBe("");
    expect(range(valuesPut(upper, 0, operandOf("1", "Int64")))).toBe("amount BETWEEN 1 AND 9");
  });

  it("writes a value as the column needs it", () => {
    expect(operandOf("5", "String")).toEqual({ kind: "text", text: "5" });
    expect(operandOf("5", "Float64").kind).toBe("number");
    expect(operandOf("2026-01-01", "Date").kind).toBe("date");
    expect(operandOf("2026-01-01 10:00", "Datetime(time_unit='us', time_zone=None)").kind).toBe("time");
    expect(operandOf("${run.date}", "Date").kind).toBe("variable");
    expect(operatorsFor("Int64")).not.toContain("contains");
    expect(operatorsFor("String")).not.toContain("between");
    expect(operatorsFor("Date")).toContain("last");
    expect(operatorsFor("Time")).not.toContain("last");
  });
});
