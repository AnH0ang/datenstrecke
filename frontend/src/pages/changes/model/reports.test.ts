import { expect, it } from "vitest";

import type { Loss } from "@/entities/flow";

import { reportsSent, reportsUsing } from "./reports";

const loss: Loss = {
  dataset: "orders",
  column: "amount",
  before: "Int64",
  after: "",
  whole: false,
  readers: [],
  along: [{ dataset: "kept", column: "amount", external: false }],
};
const sales = "title: Sales\nitems:\n  - {type: chart, title: By day, dataset: kept, kind: bar, x: day, y: amount}\n";
const before = { "reports/sales.yaml": sales, "reports/other.yaml": "title: Other\nitems: []\n" };

it("names the reports that show what goes away, also further down", () => {
  const now = (after: Record<string, string>) => reportsUsing(loss, before, after).map((use) => [use.name, use.now]);
  expect(reportsUsing(loss, before, before)).toEqual([
    { name: "sales", title: "Sales", places: [{ label: "By day", text: "amount" }], now: "reads" },
  ]);
  expect(now({ ...before, "reports/sales.yaml": sales.replace("y: amount", "y: total") })).toEqual([
    ["sales", "changed"],
  ]);
  expect(now({ "reports/other.yaml": before["reports/other.yaml"] })).toEqual([["sales", "gone"]]);
  // A whole dataset takes its reports along, whatever they show of it.
  const whole = { ...loss, dataset: "kept", column: "", whole: true, along: [] };
  expect(reportsUsing(whole, before, before)[0]?.places).toEqual([{ label: "By day", text: "kept" }]);
});

it("names the reports that go to somebody new by e-mail", () => {
  const sent = (text: string, to: string) => text.replace("items:", `send_to: [${to}]\nitems:`);
  const path = "reports/sales.yaml";
  expect(reportsSent([{ path, before: sales, after: sent(sales, "team, boss") }])).toEqual([
    { title: "Sales", to: ["team", "boss"] },
  ]);
  expect(reportsSent([{ path, before: sent(sales, "team"), after: sent(sales, "team, boss") }])[0]?.to).toEqual([
    "boss",
  ]);
  expect(reportsSent([{ path, before: null, after: sent(sales, "team") }])).toHaveLength(1);
  expect(reportsSent([{ path, before: sent(sales, "team"), after: sales }])).toEqual([]);
  expect(reportsSent([{ path, before: sent(sales, "team"), after: null }])).toEqual([]);
  expect(reportsSent([{ path: "flows/main.yaml", before: null, after: sent(sales, "team") }])).toEqual([]);
});
