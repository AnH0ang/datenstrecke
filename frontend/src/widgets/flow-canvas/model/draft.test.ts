import { expect, test } from "vitest";

import { boxAt, DRAFT_SIZE, draftBox, landing, shiftInto, spotBehind } from "./draft";

const card = (x: number, y: number) => ({ x, y, width: 200, height: 80 });

test("a wire that is let go nearly level with its handle runs straight", () => {
  expect(landing({ x: 403, y: 57 }, { x: 200, y: 40 }, false)).toEqual({ x: 400, y: 40 });
  expect(landing({ x: 403, y: 87 }, { x: 200, y: 40 }, false)).toEqual({ x: 400, y: 90 });
  expect(landing({ x: 112, y: 303 }, { x: 100, y: 80 }, true)).toEqual({ x: 100, y: 300 });
});

test("a new card goes behind its input, and below what already reads it", () => {
  const source = card(0, 0);
  expect(spotBehind(source, [], false)).toEqual({ x: 260, y: 40 });
  const [first, second] = [draftBox({ x: 260, y: 40 }, false), draftBox({ x: 260, y: 140 }, false)];
  // The order of the cards does not matter.
  for (const others of [
    [first, second],
    [second, first],
  ]) {
    const spot = draftBox(spotBehind(source, others, false), false);
    expect(spot.x).toBe(260);
    expect(spot.y).toBeGreaterThanOrEqual(second.y + second.height + 10);
    expect(others.some((other) => boxAt({ x: spot.x, y: spot.y }, [other]))).toBe(false);
  }
});

test("a new card goes below its input when the flow runs down", () => {
  expect(spotBehind(card(0, 0), [], true)).toEqual({ x: 100, y: 140 });
  expect(draftBox({ x: 100, y: 140 }, true)).toEqual({ x: 10, y: 140, ...DRAFT_SIZE });
});

test("the view moves only as far as it has to", () => {
  const view = { width: 1000, height: 600 };
  expect(shiftInto({ x: 100, y: 100, ...DRAFT_SIZE }, view, 20)).toEqual({ x: 0, y: 0 });
  expect(shiftInto({ x: 900, y: -40, ...DRAFT_SIZE }, view, 20)).toEqual({ x: -100, y: 60 });
  // A card that is larger than the view shows its near side.
  expect(shiftInto({ x: 300, y: 100, width: 2000, height: 60 }, view, 20)).toEqual({ x: -280, y: 0 });
});
