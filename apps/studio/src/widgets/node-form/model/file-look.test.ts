import { expect, test } from "vitest";

import { type FileLook, headerMove, lookApply, lookNotes, lookWords, namesSeen } from "./file-look";

const CSV: FileLook = {
  options: { separator: ";", encoding: "cp1252", skip_lines: 2, decimal_comma: true, thousands: "." },
  lines: [
    { number: 1, cells: ["Umsatzbericht", ""] },
    { number: 3, cells: ["Kunde", "Umsatz"] },
    { number: 4, cells: ["Müller", "1.234,50"] },
  ],
  header: 3,
  letters: [],
  sheet: "",
  sheets: [],
  unsure: [],
};
const SHEET: FileLook = {
  options: { sheet_name: "November", range: "D3" },
  lines: [
    { number: 1, cells: ["Bericht", "", ""] },
    { number: 2, cells: ["", "", "Stand"] },
    { number: 3, cells: ["", "Kunde", "Umsatz"] },
  ],
  header: 3,
  letters: ["C", "D", "E"],
  sheet: "November",
  sheets: ["Oktober", "November"],
  unsure: [],
};

test("what a look finds replaces what was there, and leaves the rest alone", () => {
  expect(lookApply({ null_values: "n/a", try_parse_dates: true }, CSV)).toEqual({
    null_values: "n/a",
    ...CSV.options,
  });
});

test("another line can be the header", () => {
  expect(headerMove(CSV, 1).options).toEqual({
    separator: ";",
    encoding: "cp1252",
    decimal_comma: true,
    thousands: ".",
  });
  expect(headerMove(CSV, 4)).toMatchObject({ header: 4, options: { skip_lines: 3 } });
  expect(headerMove(SHEET, 2).options).toEqual({ sheet_name: "November", range: "E2" });
  expect(headerMove(SHEET, 1).options).toEqual({ sheet_name: "November" });
});

test("a look says in words what it has found", () => {
  expect(lookWords(CSV, "a.csv")).toBe("Semicolon · 1.234,56 · Windows · header in line 3");
  expect(lookWords(SHEET, "a.xlsx")).toBe("from cell D3");
  expect(lookWords({ ...CSV, options: {} }, "a.csv")).toBe("");
  const codes = { ...CSV, options: { schema_overrides: { PLZ: "String", Konto: "String" } } };
  expect(lookWords(codes, "a.csv")).toBe("PLZ, Konto as text");
});

test("other sheets and numbers with two meanings are worth a note", () => {
  const first = { ...SHEET, sheet: "Oktober", options: {} };
  expect(lookNotes(first, "a.xlsx")).toEqual(["This is the sheet Oktober. There are also: November."]);
  // Somebody has chosen this one.
  expect(lookNotes(SHEET, "a.xlsx")).toEqual(["Read as: from cell D3."]);
  expect(lookNotes({ ...CSV, options: {}, unsure: ["lat"] }, "a.csv")[0]).toContain("In lat, 1.234 counts as");
});

test("the names of the columns are in the line of the header", () => {
  expect(namesSeen(CSV, CSV.options)).toEqual(["Kunde", "Umsatz"]);
  expect(namesSeen(CSV, { skip_lines: 0 })).toEqual(["Umsatzbericht"]);
  expect(namesSeen(SHEET, { range: "D3:E9" })).toEqual(["Kunde", "Umsatz"]);
  expect(namesSeen(SHEET, { range: "D40" })).toEqual([]);
});
