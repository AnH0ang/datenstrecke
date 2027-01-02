import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";

import {
  columnsMoved,
  datasetNamed,
  droppedOn,
  dropUsual,
  dropWays,
  optionsKept,
  uploadFree,
  uploadOf,
} from "./file-drops";

const graph = graphDerive({
  "flows/main.yaml": `datasets:
  orders: {connection: project, path: orders.csv}
  events: {connection: project, path: events/*.csv}
  lake: {connection: lake, path: lake.csv}
  totals: {}
transforms:
  sum_up: {type: query, inputs: {data: orders}, outputs: {data: totals}, ops: []}
`,
});
const file = (name: string) => new File(["id\n1\n"], name);

test("only a dataset that reads one uploaded file can get another one", () => {
  const read = ["orders", "events", "lake", "totals", "sum_up"].map((name) => uploadOf(graph.byName[name]));
  expect(read).toEqual(["orders.csv", undefined, undefined, undefined, undefined]);
  expect(uploadOf(undefined)).toBeUndefined();
});

test("somebody has to decide when a file lands on a dataset or has the name of another one", () => {
  const ask = (name: string, onto?: string) => {
    const found = droppedOn(graph, file(name), onto, ["orders.csv", "old.csv"]);
    return found && [found.dataset, found.before, dropWays(found), dropUsual(found)];
  };
  expect(ask("november.csv", "orders")).toEqual(["orders", "orders.csv", ["replace", "switch", "add"], "switch"]);
  expect(ask("orders.csv")).toEqual(["orders", "orders.csv", ["replace", "switch", "add"], "replace"]);
  // A workbook can't be called orders.csv.
  expect(ask("november.xlsx", "orders")).toEqual(["orders", "orders.csv", ["switch", "add"], "switch"]);
  expect(ask("old.csv")).toEqual([undefined, "old.csv", ["replace", "add"], "replace"]);
  expect(ask("new.csv")).toBeUndefined();
  expect(ask("new.csv", "lake")).toBeUndefined();
});

test("a file gets a name that is free", () => {
  expect(uploadFree("sales.csv", [])).toBe("sales.csv");
  expect(uploadFree("sales.csv", ["sales.csv", "sales_2.csv"])).toBe("sales_3.csv");
});

test("a dataset is named after its file", () => {
  expect(datasetNamed("Umsätze 2026 (Größe).csv", [])).toBe("umsaetze_2026_groesse");
  expect(datasetNamed("2026 Café.xlsx", [])).toBe("cafe");
  expect(datasetNamed("2026.csv", ["data"])).toBe("data_2");
});

test("the settings of a file stay with files of the same format", () => {
  const value = { path: "orders.csv", options: { separator: ";" } };
  expect(optionsKept(value, "november.CSV")).toEqual({ separator: ";" });
  expect(optionsKept(value, "november.xlsx")).toBeUndefined();
});

test("columns that come and go are named", () => {
  expect(columnsMoved(["id", "region"], ["id", "area"])).toEqual({ gone: ["region"], fresh: ["area"] });
  // Nobody knows the columns of a file that was never read.
  expect(columnsMoved([], ["id"])).toEqual({ gone: [], fresh: [] });
});
