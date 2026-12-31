import { expect, test } from "vitest";

import { placeBeside, placeCorner, placeInside } from "./place";

const view = { width: 1440, height: 900 };
const card = { width: 320, height: 200 };

test("a card stands below what it points at, or else above it", () => {
  expect(placeBeside({ left: 400, top: 100, width: 400, height: 50 }, card, view)).toEqual({ left: 440, top: 164 });
  expect(placeBeside({ left: 400, top: 800, width: 400, height: 50 }, card, view)).toEqual({ left: 440, top: 586 });
});

test("beside a pane as high as the window, it goes to the side with room", () => {
  const pane = { top: 56, height: 844 };
  expect(placeBeside({ ...pane, left: 1000, width: 440 }, card, view)).toEqual({ left: 666, top: 378 });
  expect(placeBeside({ ...pane, left: 56, width: 940 }, card, view)).toEqual({ left: 1010, top: 378 });
  expect(placeBeside({ ...pane, left: 256, width: 1184 }, card, view)).toBeUndefined();
});

test("it never leaves the window", () => {
  expect(placeBeside({ left: 0, top: 100, width: 60, height: 40 }, card, view)).toEqual({ left: 16, top: 154 });
  expect(placeInside({ left: 1300, top: 850 }, card, view)).toEqual(placeCorner(card, view));
  // The first line of a card that is too high for the window can still be read.
  expect(placeCorner({ width: 320, height: 500 }, { width: 360, height: 400 })).toEqual({ left: 24, top: 16 });
});
