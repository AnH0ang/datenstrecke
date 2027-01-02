import { expect, test } from "vitest";

import { type FileOption, fileOptions, fileOptionSet, optionsSplit } from "./file-options";

const option = (fields: FileOption[], id: string): FileOption => fields.find((field) => field.id === id)!;

test("each format has the settings that most files need", () => {
  const ids = (value: Record<string, unknown>, written = false) =>
    fileOptions(value, written).map((field) => `${field.id}:${field.names.join("+")}`);
  expect(ids({ path: "a.csv" })).toEqual([
    "separator:separator",
    "numbers:decimal_comma+thousands",
    "encoding:encoding",
    "header:skip_lines",
    "dates:try_parse_dates",
  ]);
  expect(ids({ path: "a.csv" }, true)).toEqual(["separator:separator"]);
  expect(ids({ path: "a.xlsx" })).toEqual(["sheet:sheet_name", "range:range"]);
  expect(ids({ path: "a.xlsx" }, true)).toEqual(["sheet:worksheet"]);
  expect(ids({ path: "a.ods" })).toEqual(["sheet:sheet_name"]);
  expect(ids({ path: "a.parquet" })).toEqual([]);
});

test("the usual value is no option, and a tab is usual in a file of tabs", () => {
  const comma = option(fileOptions({ path: "a.csv" }, false), "separator");
  expect([comma.read({}), comma.write(","), comma.write(";")]).toEqual([",", {}, { separator: ";" }]);
  const tab = option(fileOptions({ path: "a.tsv", format: "csv" }, false), "separator");
  expect([tab.read({}), tab.write("\t"), tab.write(",")]).toEqual(["\t", {}, { separator: "," }]);
});

test("a way to write numbers is two options", () => {
  const numbers = option(fileOptions({ path: "a.csv" }, false), "numbers");
  const german = { decimal_comma: true, thousands: "." };
  expect([numbers.read(german), numbers.write(",.")]).toEqual([",.", german]);
  expect([numbers.read({}), numbers.write(".")]).toEqual([".", {}]);
  expect(fileOptionSet({ ...german, separator: ";" }, numbers, ".'")).toEqual({ separator: ";", thousands: "'" });
});

test("the header is counted from 1, and lines above it are skipped", () => {
  const header = option(fileOptions({ path: "a.csv" }, false), "header");
  expect([header.read({}), header.read({ skip_lines: 3 })]).toEqual(["1", "4"]);
  expect([header.write("4"), header.write("1"), header.write("")]).toEqual([{ skip_lines: 3 }, {}, {}]);
});

test("a value that the list lacks is a choice as well", () => {
  const fields = fileOptions({ path: "a.csv", options: { separator: "~", encoding: "latin2" } }, false);
  const values = (id: string) => {
    const found = option(fields, id);
    return found.kind === "choice" ? found.choices.map((choice) => choice.value) : [];
  };
  expect([values("separator").at(-1), values("encoding").at(-1)]).toEqual(["~", "latin2"]);
});

test("options without a field stay in the list of the others", () => {
  const options = { separator: ";", thousands: ".", null_values: "n/a" };
  expect(optionsSplit(options, fileOptions({ path: "a.csv", options }, false))).toEqual({
    own: { separator: ";", thousands: "." },
    others: { null_values: "n/a" },
  });
});
