import { readFileSync } from "node:fs";

import { expect, test } from "vitest";

import { type Place, placeRead, type Report, type ReportItem, reportRead } from "@/entities/report";

import { arranged, draftOf, draftWrite, moved, nudge, settled, textFit, type Tile, tileAdd } from "./draft";

const text = readFileSync("../../examples/bikeshare/reports/demand.yaml", "utf8");
const saved = reportRead(text) as Report;
const none = () => undefined;
const at = (x: number, y: number, width: number, height: number): Place => ({ x, y, width, height });
const tile = (id: string, place?: Place, type: ReportItem["type"] = "chart"): Tile => ({
  id,
  item: { type, ...(place ? { place } : {}) },
});
const where = (tiles: Tile[]) =>
  Object.fromEntries(tiles.map(({ id, item }) => [id, Object.values(placeRead(item) ?? {})]));

test("a draft that nobody changed is the file that it came from", () => {
  expect(draftWrite(text, draftOf(saved), saved)).toBe(text);
});

test("a tile that moves takes its comments along, and every tile gets a place", () => {
  const file = `title: Two
items:
  - type: chart
    dataset: a # why a
    kind: figure
    width: half

  # the second
  - type: chart
    dataset: b
    kind: figure
    width: half
`;
  const report = reportRead(file) as Report;
  const draft = draftOf(report);
  const swapped = { ...draft, tiles: arranged(draft.tiles, [at(6, 0, 6, 4), at(0, 0, 6, 4)]) };
  const written = draftWrite(file, swapped, report);
  expect(written).toContain("dataset: a # why a");
  expect(written).toContain("    place: {x: 6, y: 0, width: 6, height: 4}");
  expect(written).not.toContain("width: half");
  expect(reportRead(written)?.items.map((item) => item.dataset)).toEqual(["b", "a"]);
  expect(written.indexOf("# the second")).toBeLessThan(written.indexOf("dataset: b"));
});

test("a new tile goes where there is room, and else below the others", () => {
  const first = tileAdd([], tile("a"), none);
  expect(where(first)).toEqual({ a: [0, 0, 6, 9] });
  const second = tileAdd(first, tile("b"), none);
  expect(where(second)).toEqual({ a: [0, 0, 6, 9], b: [6, 0, 6, 9] });
  expect(where(tileAdd(second, tile("c"), none))).toMatchObject({ c: [0, 9, 6, 9] });
  // Below something that is not as high as its neighbor.
  const uneven = [tile("a", at(0, 0, 6, 9)), tile("b", at(6, 0, 3, 5))];
  expect(where(tileAdd(uneven, tile("c"), none))).toMatchObject({ c: [6, 5, 6, 9] });
});

test("a copy goes below its original in the same size, and what stood there makes room", () => {
  const tiles = [tile("a", at(0, 0, 4, 5)), tile("b", at(4, 0, 8, 5)), tile("c", at(0, 5, 12, 4))];
  const added = tileAdd(tiles, tile("copy", at(0, 0, 4, 5)), none, "a");
  expect(where(added)).toEqual({ a: [0, 0, 4, 5], b: [4, 0, 8, 5], copy: [0, 5, 4, 5], c: [0, 10, 12, 4] });
  expect(added.map(({ id }) => id)).toEqual(["a", "b", "copy", "c"]);
});

test("arrow keys move a tile and change its size, up to the edges of the page", () => {
  const places = [at(0, 0, 6, 4), at(6, 0, 6, 4), at(0, 4, 12, 5)];
  const tiles = places.map((place, index) => tile(String(index), place));
  const pressed = (index: number, key: string, resize = false) => nudge(tiles, places, index, key, resize);
  // The tile below gives way, and the one beside it stays.
  expect(pressed(0, "ArrowDown")).toEqual([at(0, 9, 6, 4), at(6, 0, 6, 4), at(0, 4, 12, 5)]);
  expect(pressed(2, "ArrowUp")).toEqual([at(0, 5, 6, 4), at(6, 5, 6, 4), at(0, 0, 12, 5)]);
  expect(pressed(0, "ArrowDown", true)?.[0]).toEqual(at(0, 0, 6, 5));
  expect(pressed(1, "ArrowLeft", true)?.[1]).toEqual(at(6, 0, 5, 4));
  expect(pressed(0, "ArrowUp")).toBeNull();
  expect(pressed(0, "ArrowLeft")).toBeNull();
  expect(pressed(1, "ArrowRight", true)).toBeNull();
  // A chart that is any lower can't be read.
  expect(pressed(0, "ArrowUp", true)).toBeNull();
  expect(pressed(0, "Enter")).toBeNull();
});

test("a text gets more room when it grows, and keeps what somebody gave it", () => {
  const long = { type: "text", text: "word ".repeat(200), place: at(0, 0, 6, 1) } satisfies ReportItem;
  expect((textFit(long).place as Place).height).toBeGreaterThan(5);
  // A place that somebody wrote only half of is none.
  const half = { ...long, place: { x: 0 } };
  expect(textFit(half)).toBe(half);
  const large = { ...long, text: "short", place: at(0, 0, 6, 8) };
  expect(textFit(large)).toBe(large);
});

test("tiles of a row trade places, and a small push changes nothing", () => {
  const row = [at(0, 0, 4, 4), at(4, 0, 4, 4), at(8, 0, 4, 4), at(0, 4, 12, 5)];
  expect(moved(row, 0, at(5, 1, 4, 4)).map(({ x, y }) => [x, y])).toEqual([
    [4, 0],
    [0, 0],
    [8, 0],
    [0, 4],
  ]);
  expect(moved(row, 2, at(0, 0, 4, 4)).map(({ x }) => x)).toEqual([4, 8, 0, 0]);
  expect(moved(row, 0, at(1, 1, 4, 4))).toEqual(row);
  // Of two that are not as wide, both stay on the page.
  const uneven = [at(0, 0, 8, 4), at(8, 0, 4, 4)];
  expect(moved(uneven, 1, at(1, 0, 4, 4))).toEqual([at(4, 0, 8, 4), at(0, 0, 4, 4)]);
});

test("a tile goes above or below another one once it has passed its middle", () => {
  const column = [at(0, 0, 12, 4), at(0, 4, 12, 6), at(0, 10, 12, 4)];
  const order = (index: number, y: number) =>
    moved(column, index, { ...(column[index] as Place), y }).map((place) => place.y);
  expect(order(0, 2)).toEqual([0, 4, 10]);
  expect(order(0, 4)).toEqual([6, 0, 10]);
  expect(order(0, 12)).toEqual([10, 0, 6]);
  expect(order(2, 8)).toEqual([0, 4, 10]);
  expect(order(2, 6)).toEqual([0, 8, 4]);
  expect(order(2, 0)).toEqual([4, 8, 0]);
});

test("a tile from another row pushes down what stands where it goes", () => {
  const places = [at(0, 0, 6, 4), at(6, 0, 6, 4), at(0, 4, 6, 4)];
  expect(moved(places, 2, at(6, 0, 6, 4))).toEqual([at(0, 0, 6, 4), at(6, 4, 6, 4), at(6, 0, 6, 4)]);
  // Free room is only free room.
  expect(moved(places, 2, at(6, 4, 6, 4))[2]).toEqual(at(6, 4, 6, 4));
});

test("what goes away leaves no gap, and a page without places goes on to flow", () => {
  const tiles = [tile("a", at(0, 5, 6, 4)), tile("b", at(6, 9, 6, 4))];
  expect(where(settled(tiles))).toEqual({ a: [0, 0, 6, 4], b: [6, 0, 6, 4] });
  const flowing = [tile("a"), tile("b", at(0, 5, 6, 4))];
  expect(settled(flowing)).toBe(flowing);
});
