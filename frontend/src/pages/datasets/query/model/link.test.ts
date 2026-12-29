import { expect, test } from "vitest";

import { queryLink, queryLinkRead } from "./link";

const PAGE = "https://studio.example.com/projects/shop/query?env=work";
const QUERY =
  "SELECT plan, COUNT(*) AS n -- Größe > 5 ✓\nFROM customers\nWHERE name <> 'a&b#c' OR name ~ '>>>???~~~'\n";
const hashOf = (link: string | null) => new URL(link ?? "").hash;

test("a link brings a query and its chart back", () => {
  const chart = { kind: "bar", x: "plan", y: "n", measure: "sum" } as const;
  expect(queryLinkRead(hashOf(queryLink(PAGE, QUERY)))).toEqual({ query: QUERY });
  expect(queryLinkRead(hashOf(queryLink(PAGE, QUERY, chart)))).toEqual({ query: QUERY, chart });
});

test("the query is only behind the #, in letters that nobody cuts off", () => {
  const link = queryLink(PAGE, QUERY) ?? "";
  expect(link.split("#")[0]).toBe(PAGE);
  expect(hashOf(link)).toMatch(/^#q=[\w-]+$/);
  expect(hashOf(link)).toMatch(/[_-]/);
});

test("a query that makes the address too long has no link", () => {
  expect(queryLink(PAGE, "x".repeat(5_500))).not.toBeNull();
  expect(queryLink(PAGE, "x".repeat(6_500))).toBeNull();
});

test("a link that was cut off, or that is about something else, opens nothing", () => {
  const hash = hashOf(queryLink(PAGE, QUERY));
  for (const wrong of [hash.slice(0, 20), "#q=", "#q=%%%", "#other", "", "#q=W10"])
    expect(queryLinkRead(wrong)).toBeNull();
});
