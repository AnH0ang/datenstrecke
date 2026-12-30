import { expect, test } from "vitest";

import { heightOf, placeRead, placesOf, tidy } from "./place";
import type { ReportItem } from "./report";

const figure: ReportItem = { type: "chart", kind: "figure", width: "third" };
const chart: ReportItem = { type: "chart", kind: "bar", width: "half" };

test("a place counts only when it is on the page", () => {
  const place = { x: 6, y: 0, width: 6, height: 4 };
  expect(placeRead({ type: "chart", place })).toEqual(place);
  for (const wrong of [{ ...place, x: 7 }, { ...place, height: 0 }, { ...place, y: 0.5 }, { x: 1 }, "left", null])
    expect(placeRead({ type: "chart", place: wrong })).toBeNull();
});

test("items without a place follow each other by their width", () => {
  const places = placesOf([figure, figure, figure, chart, chart, { type: "text", text: "Hello" }]);
  expect(places.map(({ x, y, width }) => [x, y, width])).toEqual([
    [0, 0, 4],
    [4, 0, 4],
    [8, 0, 4],
    [0, 4, 6],
    [6, 4, 6],
    [0, 13, 12],
  ]);
});

test("what stands in one line is equally high", () => {
  const trend = { ...figure, trend: "day" };
  expect(placesOf([figure, trend, figure, chart]).map(({ y, height }) => [y, height])).toEqual([
    [0, 5],
    [0, 5],
    [0, 5],
    [5, 9],
  ]);
});

test("an item that was added later stands below the ones with a place", () => {
  const placed = { ...chart, place: { x: 0, y: 0, width: 12, height: 7 } };
  expect(placesOf([placed, figure])[1]).toEqual({ x: 0, y: 7, width: 4, height: 4 });
});

test("a table is as high as its rows, once somebody knows how many there are", () => {
  const table: ReportItem = { type: "table", rows: 10 };
  expect(heightOf(table, 6, 2)).toBeLessThan(heightOf(table));
  expect(heightOf({ type: "table", rows: 500 })).toBe(16);
});

test("no gap is left above an item, and nothing lies on something else", () => {
  const place = { x: 0, y: 0, width: 6, height: 4 };
  expect(tidy([place, { ...place, y: 20 }])[1]).toEqual({ ...place, y: 4 });
  expect(tidy([place, { ...place, x: 3, y: 2 }])[1]).toMatchObject({ x: 3, y: 4 });
  // Of two that want the same place, one can go first.
  expect(tidy([place, place]).map(({ y }) => y)).toEqual([0, 4]);
  expect(tidy([place, place], 1).map(({ y }) => y)).toEqual([4, 0]);
});
