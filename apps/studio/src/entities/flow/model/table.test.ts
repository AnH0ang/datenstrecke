import { expect, test } from "vitest";

import { cellsParse, isTable, tableOf, tableRead, tableWrite, typeGuess } from "./table";

test("cells come from a spreadsheet or from a CSV file", () => {
  expect(cellsParse("a\tb\n1\t2\n")).toEqual([
    ["a", "b"],
    ["1", "2"],
  ]);
  expect(cellsParse('name;note\r\nx;"one; ""two""\nthree"')).toEqual([
    ["name", "note"],
    ["x", 'one; "two"\nthree'],
  ]);
});

test("a sentence is no table", () => {
  expect(isTable("Hello, world")).toBe(false);
  expect(isTable("Dear all,\nsee you, at noon, tomorrow")).toBe(false);
  expect(isTable("a,b\n1,2")).toBe(true);
});

test("the type of a column fits all of its values", () => {
  expect(typeGuess(["1", "", "20"])).toBe("Int64");
  expect(typeGuess(["1", "2.5"])).toBe("Float64");
  expect(typeGuess(["01067", "80331"])).toBe("String");
  expect(typeGuess(["true", "FALSE"])).toBe("Boolean");
  expect(typeGuess(["2026-01-31"])).toBe("Date");
  expect(typeGuess(["2026-01-31 10:00", "2026-01-31T10:00:05"])).toBe("Datetime");
  expect(typeGuess(["-", "e5"])).toBe("String");
  expect(typeGuess(["", ""])).toBe("String");
});

test("the first row names the columns only when it reads like names", () => {
  expect(
    tableRead([
      ["city", "size"],
      ["Bonn", "3"],
    ]).columns,
  ).toEqual([
    { name: "city", type: "String" },
    { name: "size", type: "Int64" },
  ]);
  expect(tableRead([["Bonn", "3"], ["Köln"]])).toEqual({
    columns: [
      { name: "column_1", type: "String" },
      { name: "column_2", type: "Int64" },
    ],
    rows: [
      ["Bonn", "3"],
      ["Köln", ""],
    ],
  });
});

test("what is written reads the same again, also a text that does not fit", () => {
  const table = tableRead(cellsParse("code,share,open\n007,0.5,true\n,x,"));
  expect(table.columns.map((column) => column.type)).toEqual(["String", "String", "Boolean"]);
  table.columns[1]!.type = "Float64";
  expect(tableWrite(table)).toEqual({
    types: { code: "String", share: "Float64", open: "Boolean" },
    rows: [
      ["007", 0.5, true],
      [null, "x", null],
    ],
  });
  expect(tableOf(tableWrite(table))).toEqual(table);
});
