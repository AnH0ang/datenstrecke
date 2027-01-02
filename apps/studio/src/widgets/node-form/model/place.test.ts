import { expect, test } from "vitest";

import { formatName, incrementalSet, isSeveral, paramParse, placeKind, placeKindOf, placeMove } from "./place";

const FILE = "flows/main.yaml";
const flow = (body: string) => ({ [FILE]: `datasets:\n  orders:\n    connection: api\n${body}` });

test("a connection says what its datasets name", () => {
  const types = ["rest", "sftp", "webdav", "sharepoint", "iceberg", "google_sheets", "hubspot", "other", undefined];
  expect(types.map(placeKindOf)).toEqual([
    "request",
    "path",
    "path",
    "path",
    "table",
    "table",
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

test("reading only what has changed names a column for the file and keeps a snapshot", () => {
  const files = flow("    path: a/*.csv\n    stored: false\n");
  const on = incrementalSet(files, "orders", { path: "a/*.csv", stored: false }, true, ["id", "source_file"]);
  expect(on[FILE]).toBe(flow("    path: a/*.csv\n    file_column: source_file_2\n    incremental: true\n")[FILE]);
  const named = flow("    path: a/*.csv\n    file_column: file\n");
  const kept = incrementalSet(named, "orders", { path: "a/*.csv", file_column: "file" }, true, ["id", "file"]);
  expect(kept[FILE]).toContain("file_column: file\n    incremental: true");
  expect(incrementalSet(kept, "orders", {}, false, [])[FILE]).toBe(named[FILE]);
});

test("a pattern and a folder lead to several files", () => {
  expect(["a/*.csv", "events", "a.csv", "x.parquet", ""].map(isSeveral)).toEqual([true, true, false, false, false]);
});

test("a format comes from the setting or from the name of the file", () => {
  expect(formatName({ path: "a.CSV" })).toBe("csv");
  expect(formatName({ path: "a", format: "csv" })).toBe("csv");
  expect(formatName({ path: "days/*.tsv", format: "csv" })).toBe("tsv");
  expect(["a.xlsx", "a.xls", "a.ods", "a.parquet", "events"].map((path) => formatName({ path }))).toEqual([
    "excel",
    "excel",
    "ods",
    "parquet",
    "",
  ]);
  expect(formatName({ request: { path: "export.csv?year=2026" } })).toBe("csv");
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
