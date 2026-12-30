import { expect, test } from "vitest";

import { formatOption, isSeveral, paramParse, placeKind, placeKindOf, placeMove } from "./place";

const FILE = "flows/main.yaml";
const flow = (body: string) => ({ [FILE]: `datasets:\n  orders:\n    connection: api\n${body}` });

test("a connection says what its datasets name", () => {
  expect(["rest", "sftp", "webdav", "iceberg", "other", undefined].map(placeKindOf)).toEqual([
    "request",
    "path",
    "path",
    "table",
    undefined,
    undefined,
  ]);
  expect([{ path: "a" }, { query: "" }, { table: "" }, { request: {} }].map(placeKind)).toEqual([
    "path",
    "table",
    "table",
    "request",
  ]);
});

test("a dataset that moves to a web service leaves the settings of files behind", () => {
  const files = flow("    path: a/*.csv\n    file_column: file\n    options:\n      separator: ;\n    stored: true\n");
  const moved = placeMove(files, "orders", "path", "request");
  expect(moved[FILE]).toBe(
    'datasets:\n  orders:\n    connection: api\n    stored: true\n    request:\n      path: ""\n',
  );
  expect(placeMove(moved, "orders", "request", "table")[FILE]).toContain('    table: ""\n');
});

test("a pattern and a folder lead to several files", () => {
  expect(["a/*.csv", "events", "a.csv", "x.parquet", ""].map(isSeveral)).toEqual([true, true, false, false, false]);
});

test("each format has the option that most files need", () => {
  expect(formatOption({ path: "a.CSV" }, false)?.name).toBe("separator");
  const other = formatOption({ path: "a", format: "csv", options: { separator: "~" } }, false)?.choices;
  expect([other?.unset, other?.options.at(-1)?.value]).toEqual([",", "~"]);
  expect(formatOption({ path: "days/*.tsv", format: "csv" }, false)?.choices?.unset).toBe("\t");
  expect(formatOption({ path: "a.xlsx" }, false)?.name).toBe("sheet_name");
  expect(formatOption({ path: "a.xlsx" }, true)?.name).toBe("worksheet");
  expect(formatOption({ request: { path: "export.csv?year=2026" } }, false)?.name).toBe("separator");
  expect(formatOption({ path: "a.parquet" }, false)).toBeUndefined();
});

test("a parameter is a number only when nothing gets lost", () => {
  expect(["100", "1.5", "007", "true", "${run.date}", "['a', 'b']", "[a"].map(paramParse)).toEqual([
    100,
    1.5,
    "007",
    "true",
    "${run.date}",
    ["a", "b"],
    "[a",
  ]);
});
