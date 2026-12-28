import { describe, expect, test } from "vitest";

import { type Source, sqlFollow } from "./select";

/** Follows `amount` of the table `orders`, which also has an id and a kind. `people` has an id, a name and a city. */
function follow(sql: string): Record<string, string> | null {
  const tables = new Map<string, Source>([
    ["orders", { tracked: new Map([["amount", "same"]]), columns: ["id", "kind", "amount"] }],
    ["people", { tracked: new Map(), columns: ["id", "name", "city"] }],
  ]);
  const found = sqlFollow(sql, tables);
  return found && Object.fromEntries(found);
}

describe("what a statement makes of a column", () => {
  test("handed on, renamed and computed", () => {
    expect(follow("SELECT id, amount FROM orders")).toEqual({ amount: "same" });
    expect(follow('SELECT o.amount AS "Total sum", kind FROM orders AS o')).toEqual({ "Total sum": "same" });
    expect(follow("select kind, sum(amount) as total, count(*) as n from orders group by kind")).toEqual({
      total: "made",
    });
    expect(follow("SELECT SUM(CAST(amount AS DOUBLE)) FILTER (WHERE id > 1) total FROM orders")).toEqual({
      total: "made",
    });
    // Polars calls an expression without a name after its first column.
    expect(follow("SELECT ROUND(amount, 1) FROM orders")).toEqual({ amount: "made" });
  });

  test("a column that only decides which rows are there goes nowhere", () => {
    expect(follow("SELECT id FROM orders WHERE amount > 1 ORDER BY amount")).toEqual({});
  });

  test("a text, a comment and a type are no columns", () => {
    expect(follow("SELECT 'amount' AS a, CAST(id AS amount) AS b /* amount */ FROM orders -- amount")).toEqual({});
  });

  test("a star takes all columns, also after a join", () => {
    expect(follow("SELECT * FROM orders")).toEqual({ amount: "same" });
    expect(follow("SELECT p.*, o.amount FROM people p LEFT JOIN orders o ON p.id = o.id")).toEqual({ amount: "same" });
    expect(follow("SELECT p.* FROM people p JOIN orders o ON p.id = o.id")).toEqual({});
  });

  test("a table that the statement makes itself", () => {
    const sql = `
      WITH big AS (SELECT id, amount * 2 AS twice FROM orders WHERE amount > 5),
           sums AS (SELECT id, SUM(twice) AS total FROM big GROUP BY id)
      SELECT p.name, s.total, (SELECT MAX(twice) FROM big) AS highest, (SELECT COUNT(*) FROM people) AS n
      FROM people p JOIN sums s ON p.id = s.id`;
    expect(follow(sql)).toEqual({ total: "made", highest: "made" });
    expect(follow("SELECT q.a FROM (SELECT amount AS a, id AS b FROM orders) q")).toEqual({ a: "same" });
    expect(follow("SELECT q.b FROM (SELECT amount AS a, id AS b FROM orders) q")).toEqual({});
  });

  test("a union goes by the order of the columns", () => {
    expect(follow("SELECT id, city AS x FROM people UNION ALL SELECT id, amount FROM orders")).toEqual({ x: "same" });
    expect(follow("SELECT * FROM people UNION ALL SELECT kind, amount, id FROM orders")).toEqual({ name: "same" });
  });

  test("the field of a struct belongs to its column", () => {
    expect(follow("SELECT amount.net AS net, orders.amount AS a FROM orders")).toEqual({ net: "made", a: "same" });
  });

  test("what is not understood is not guessed", () => {
    expect(follow("SELECT * EXCLUDE (kind) FROM orders")).toBeNull();
    expect(follow("SELECT amount FROM somewhere")).toBeNull();
    expect(follow("SELECT amount FROM UNNEST(orders)")).toBeNull();
    expect(follow("FROM orders SELECT amount")).toBeNull();
  });
});
