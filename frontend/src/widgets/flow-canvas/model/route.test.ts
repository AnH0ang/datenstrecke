import { expect, test } from "vitest";

import { wirePath, wireWay } from "./route";

const at = (x: number, y: number) => ({ x, y });

test("a wire follows the way of the layout between where its handles are now", () => {
  // The layout left a at 208,97 and went over the cards in between. Both cards have since snapped to the grid.
  const route = [at(208, 97), at(218, 97), at(218, 56), at(920, 56), at(920, 97), at(950, 97)];
  expect(wireWay(at(200, 100), at(960, 90), route, false)).toEqual([
    at(200, 100),
    at(218, 100),
    at(218, 56),
    at(920, 56),
    at(920, 90),
    at(960, 90),
  ]);
});

test("the first and the last turn keep clear of the cards", () => {
  const route = [at(208, 97), at(212, 97), at(212, 150), at(248, 150)];
  // The source snapped to the right, up to where the wire turned.
  expect(wireWay(at(212, 100), at(250, 150), route, false)).toEqual([
    at(212, 100),
    at(220, 100),
    at(220, 150),
    at(250, 150),
  ]);
});

test("a straight wire gets one step when a card snapped away", () => {
  const route = [at(208, 97), at(248, 97)];
  expect(wireWay(at(210, 100), at(250, 100), route, false)).toEqual([at(210, 100), at(250, 100)]);
  expect(wireWay(at(210, 100), at(250, 110), route, false)).toEqual([
    at(210, 100),
    at(230, 100),
    at(230, 110),
    at(250, 110),
  ]);
});

test("top to bottom, a wire turns on the other axis", () => {
  const route = [at(97, 208), at(97, 218), at(56, 218), at(56, 400)];
  expect(wireWay(at(100, 200), at(60, 410), route, true)).toEqual([
    at(100, 200),
    at(100, 218),
    at(60, 218),
    at(60, 410),
  ]);
});

test("a wire without a way, or one that runs backwards, has none to follow", () => {
  expect(wireWay(at(0, 0), at(100, 0), undefined, false)).toBeNull();
  expect(wireWay(at(100, 0), at(0, 0), [at(100, 0), at(0, 0)], false)).toBeNull();
});

test("a path rounds its corners and knows its middle", () => {
  const [path, x, y] = wirePath([at(0, 0), at(40, 0), at(40, 40), at(100, 40)]);
  expect(path).toBe("M 0 0 L 30 0 Q 40 0 40 10 L 40 30 Q 40 40 50 40 L 100 40");
  expect([x, y]).toEqual([40, 30]);
  // A corner between two short stretches is rounded by half of the shorter one.
  expect(wirePath([at(0, 0), at(8, 0), at(8, 10), at(50, 10)])[0]).toBe(
    "M 0 0 L 4 0 Q 8 0 8 4 L 8 5 Q 8 10 13 10 L 50 10",
  );
});
