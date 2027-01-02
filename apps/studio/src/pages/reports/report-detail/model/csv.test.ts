import { expect, test } from "vitest";

import { csvOf } from "./csv";
import type { Answer } from "./use-report";

const point = { series: "", row: null, low: null, q25: null, q75: null, high: null };
const chart = {
  axis: "category",
  places: ["b", "a"],
  step: null,
  every: "",
  row_axis: null,
  series: [""],
  points: [
    { ...point, x: "a", y: 1 },
    { ...point, x: "b", y: 2.5 },
  ],
  rows: 2,
  drawn: null,
  left_out: 0,
} satisfies Answer["chart"];

test("a table is saved with its rows, and no cell becomes a formula", () => {
  const columns = [
    { name: "name, first", type: "String", whole: null },
    { name: "n", type: "Int64", whole: null },
  ];
  const rows = [
    ['say "hi"', -5],
    ["=1+1", null],
  ];
  const table = { columns, rows, total: 9, totals: [], subtotals: [] };
  expect(csvOf({ table, chart: null })).toBe('"name, first",n\r\n"say ""hi""",-5\r\n\'=1+1,\r\n');
});

test("a chart is saved with a line for each point, in the order of its axis", () => {
  expect(csvOf({ table: null, chart })).toBe("place,value\r\nb,2.5\r\na,1\r\n");
  const colored = { ...chart, series: ["x", "y"], points: chart.points.map((item) => ({ ...item, series: "y" })) };
  expect(csvOf({ table: null, chart: colored })).toBe("place,series,value\r\nb,y,2.5\r\na,y,1\r\n");
  const box = { ...chart, points: [{ ...point, x: "a", low: 0, q25: 1, y: 2, q75: 3, high: 4 }] };
  expect(csvOf({ table: null, chart: box })).toBe("place,low,q25,median,q75,high\r\na,0,1,2,3,4\r\n");
});

test("Excel gets semicolons, decimal commas and a mark for UTF-8", () => {
  const table = {
    columns: [{ name: "name; first" }, { name: "n" }],
    rows: [
      ["a, b", -2.5],
      ["=1+1", 1000],
    ],
  } as unknown as NonNullable<Answer["table"]>;
  expect(csvOf({ table, chart: null }, "excel")).toBe('\uFEFF"name; first";n\r\na, b;-2,5\r\n\'=1+1;1000\r\n');
});
