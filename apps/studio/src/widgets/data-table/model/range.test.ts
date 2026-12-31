import { expect, test } from "vitest";

import { boxOf, boxSize, cellsCopy, type Range, rowsRange } from "./range";

const columns = ["id", "note", "spend"].map((name) => ({ name, type: "String", numeric: name !== "note" }));
const rows = [
  [1, "a", 1234.5],
  [2, null, 0.000_000_1],
  [3, 'two\nlines and a "word"', true],
  [4, '"quoted"', null],
];
const copied = (range: Range, header = false) => cellsCopy(columns, rows, boxOf(range), header);

test("a selection is a box, whichever corner it began in", () => {
  expect(boxOf({ from: [3, 0], to: [1, 2] })).toEqual({ top: 1, bottom: 3, left: 0, right: 2 });
  expect(boxSize(boxOf({ from: [3, 0], to: [1, 2] }))).toEqual({ rows: 3, columns: 3 });
  expect(rowsRange({ from: [3, 1], to: [1, 2] }, 3)).toEqual({ from: [3, 0], to: [1, 2] });
});

test("cells are copied as a table, with values in full and without a header", () => {
  expect(copied({ from: [0, 0], to: [1, 2] })).toBe("1\ta\t1234.5\n2\t\t1e-7");
  expect(copied({ from: [0, 1], to: [0, 2] }, true)).toBe("note\tspend\na\t1234.5");
});

test("a text that would break the table is quoted, but not when it is copied alone", () => {
  expect(copied({ from: [2, 1], to: [3, 1] })).toBe('"two\nlines and a ""word"""\n"""quoted"""');
  expect(copied({ from: [2, 1], to: [2, 1] })).toBe('two\nlines and a "word"');
  expect(copied({ from: [1, 1], to: [1, 1] })).toBe("");
});
