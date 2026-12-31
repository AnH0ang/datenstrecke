import { expect, test } from "vitest";

import { wirePath } from "./route";

const at = (x: number, y: number) => ({ x, y });

test("a wire between two level handles is a straight line with the button in its middle", () => {
  expect(wirePath(at(200, 100), at(260, 100), undefined, false)).toEqual(["M 200 100 L 260 100", 230, 100]);
});

test("a wire with nothing in its way is one curve", () => {
  expect(wirePath(at(200, 100), at(260, 180), undefined, false)).toEqual([
    "M 200 100 C 230 100 230 180 260 180",
    230,
    140,
  ]);
});

test("a wire goes straight along the cards in its way, with a curve for each turn", () => {
  // The layout left a at 208,97 and went over the cards in between. Both cards have since snapped to the grid.
  const route = [at(208, 97), at(230, 97), at(230, 20), at(900, 20), at(900, 97), at(950, 97)];
  expect(wirePath(at(200, 100), at(960, 90), route, false)).toEqual([
    "M 200 100 C 230 100 230 20 260 20 L 870 20 C 900 20 900 90 930 90 L 960 90",
    565,
    20,
  ]);
});

test("a line next to a handle is moved onto it, so that no small turn is left", () => {
  const route = [at(208, 97), at(230, 97), at(230, 104), at(900, 104), at(900, 200), at(960, 200)];
  expect(wirePath(at(200, 100), at(960, 200), route, false)?.[0]).toBe(
    "M 200 100 L 870 100 C 900 100 900 200 930 200 L 960 200",
  );
  const back = [at(208, 200), at(230, 200), at(230, 104), at(900, 104), at(900, 97), at(960, 97)];
  expect(wirePath(at(200, 200), at(960, 100), back, false)?.[0]).toBe("M 200 200 C 230 200 230 100 260 100 L 960 100");
});

test("top to bottom, a wire turns on the other axis", () => {
  expect(wirePath(at(100, 200), at(60, 260), undefined, true)).toEqual(["M 100 200 C 100 230 60 230 60 260", 80, 230]);
  const route = [at(97, 208), at(97, 230), at(20, 230), at(20, 900), at(97, 900), at(97, 950)];
  expect(wirePath(at(100, 200), at(90, 960), route, true)?.slice(1)).toEqual([20, 565]);
});

test("a wire that runs backwards has to get around its own cards", () => {
  expect(wirePath(at(100, 0), at(0, 0), undefined, false)).toBeNull();
});

test("a route that does not lead forwards is not followed", () => {
  const route = [at(200, 100), at(400, 100), at(400, 20), at(300, 20), at(300, 180), at(460, 180)];
  expect(wirePath(at(200, 100), at(460, 180), route, false)?.[0]).toBe("M 200 100 C 330 100 330 180 460 180");
});
