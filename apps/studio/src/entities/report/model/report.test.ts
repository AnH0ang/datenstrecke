import { readFileSync } from "node:fs";

import { expect, test } from "vitest";

import { itemsSet, reportSet, reportWrite } from "./edits";
import { type ReportItem, reportName, reportRead } from "./report";

const text = readFileSync("../../examples/bikeshare/reports/demand.yaml", "utf8");
const items = reportRead(text)?.items ?? [];

test("a report is read from its file, and what is none is left out", () => {
  expect(reportRead(text)).toMatchObject({ title: "Trips in the city", viewers: true });
  expect(items).toHaveLength(11);
  expect(reportRead("title: [")).toBeNull();
  expect(reportRead("title: 5\nitems: [{type: pie}, null, {type: text, text: a}]")).toEqual({
    title: "",
    description: "",
    viewers: false,
    send_to: [],
    filters: [],
    items: [{ type: "text", text: "a" }],
  });
  const filters = "filters: [{column: day}, {column: kind, label: Kind}, {label: Nothing}, day]";
  expect(reportRead(`title: a\n${filters}`)?.filters).toEqual([{ column: "day" }, { column: "kind", label: "Kind" }]);
});

test("a name for the file comes from the title", () => {
  expect(reportName("Rentals at a glance!", [])).toBe("rentals_at_a_glance");
  expect(reportName("Übersicht 2026", ["ubersicht_2026"])).toBe("ubersicht_2026_2");
  expect(reportName("2026", [])).toBe("report");
});

test("items that move keep their text, and nothing else changes", () => {
  const moved = itemsSet(text, [...items.slice(1), items[0] as ReportItem]);
  expect(reportRead(moved)?.items).toEqual([...items.slice(1), items[0]]);
  expect(moved).toContain("# A page to read");
  expect(moved).toContain("    query: |\n      SELECT STRFTIME(started_at");
  expect(itemsSet(text, items)).toBe(text);
});

test("one field of an item changes one line", () => {
  const wider = itemsSet(text, items.with(0, { ...items[0], type: "chart", title: "All trips", width: "half" }));
  const [before, after] = [text.split("\n"), wider.split("\n")];
  expect(after).toHaveLength(before.length);
  expect(after.filter((line, index) => line !== before[index])).toEqual(["    title: All trips", "    width: half"]);
});

test("a new item is written in the order in which it is read", () => {
  const chart = { width: "third", x: "day", kind: "line", dataset: "trips", type: "chart", color: "", log: false };
  const added = itemsSet("title: New\nitems: []\n", [chart as ReportItem]);
  expect(added).toBe(
    "title: New\nitems:\n  - type: chart\n    dataset: trips\n    kind: line\n    x: day\n    width: third\n",
  );
  expect(reportWrite({ title: "New", items: [chart as ReportItem] })).toBe(added);
});

test("the fields at the top are set, added above the items, and taken away", () => {
  const start = "# why\ntitle: Old # short\nitems: []\n";
  const named = reportSet(start, { title: "New", description: "For all", viewers: true, send_to: ["team"] });
  expect(reportRead(named)).toMatchObject({ title: "New", viewers: true, send_to: ["team"] });
  expect(named).toBe("# why\ntitle: New # short\ndescription: For all\nviewers: true\nsend_to:\n  - team\nitems: []\n");
  const plain = reportSet(named, { description: "", viewers: false, send_to: [] });
  expect(plain).toBe("# why\ntitle: New # short\nitems: []\n");
});
