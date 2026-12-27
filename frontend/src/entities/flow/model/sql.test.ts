import { expect, test } from "vitest";

import { sqlAliases, sqlPasses, sqlRename, sqlTables } from "./sql";

const rename = (sql: string, from: string, to: string, options = {}) => sqlRename(sql, new Map([[from, to]]), options);

test("only a column gets the new name", () => {
  expect(rename("spend > 10 AND kind = 'spend'", "spend", "total")).toBe("total > 10 AND kind = 'spend'");
  expect(rename("SUM(spend) - spending", "spend", "total")).toBe("SUM(total) - spending");
  expect(rename("${params.spend} + spend -- spend", "spend", "total")).toBe("${params.spend} + total -- spend");
  expect(rename("count(count)", "count", "n")).toBe("count(n)");
  expect(rename("CAST(day AS date)", "date", "at")).toBe("CAST(day AS date)");
  expect(rename("straße = 1", "straße", "weg")).toBe("weg = 1");
});

test("a name is quoted where SQL needs it", () => {
  expect(rename("spend DESC", "spend", "total spend")).toBe('"total spend" DESC');
  expect(rename('"Trip No" + 1', "Trip No", "trip")).toBe('"trip" + 1');
  expect(rename("a + b", "a", "order")).toBe('"order" + b');
});

test("a new column with the old name stays, and so does the order of the result", () => {
  const sql = "SELECT kind, SUM(spend) AS spend FROM t GROUP BY kind ORDER BY spend";
  expect([...sqlAliases(sql)]).toEqual(["spend"]);
  expect(rename(sql, "spend", "total", { aliases: false })).toBe(
    "SELECT kind, SUM(total) AS spend FROM t GROUP BY kind ORDER BY spend",
  );
  expect(rename("SELECT spend FROM t ORDER BY spend", "spend", "total", { aliases: false })).toBe(
    "SELECT total FROM t ORDER BY total",
  );
});

test("a table is known by its name and by its short name", () => {
  const sql = "SELECT * FROM used u JOIN bikes AS b ON u.id = b.id LEFT JOIN faults ON true";
  expect([...sqlTables(sql, "used")]).toEqual(["used", "u"]);
  expect([...sqlTables(sql, "bikes")]).toEqual(["bikes", "b"]);
  expect([...sqlTables(sql, "faults")]).toEqual(["faults"]);
  const owner = (table: string) => sqlTables(sql, "bikes").has(table);
  expect(rename("ON u.id = b.id", "id", "bike_id", { owner })).toBe("ON u.id = b.bike_id");
});

test("a statement hands on what its select list names, or takes with a star", () => {
  const any = () => true;
  expect(sqlPasses("SELECT id, spend FROM t", "spend", any)).toBe(true);
  expect(sqlPasses("SELECT * FROM t WHERE spend > 1", "spend", any)).toBe(true);
  expect(sqlPasses("SELECT id, COUNT(*) AS n FROM t WHERE spend > 1", "spend", any)).toBe(false);
  expect(sqlPasses("SELECT SUM(spend) AS spend FROM t", "spend", any)).toBe(false);
  expect(sqlPasses("WITH x AS (SELECT spend FROM t) SELECT id FROM x", "spend", any)).toBe(false);
  expect(sqlPasses("SELECT a.*, b.id FROM a JOIN b ON true", "spend", (table) => table === "b")).toBe(false);
});
