import { GRID, type Point, type Size, snap, TURN } from "@/shared/lib/layout";

import { FOOT, HEAD, TRANSFORM_WIDTH } from "./geometry";

export type Box = Point & Size;

/** The size of a new card before anybody has said what it is: a transform without rows. */
export const DRAFT_SIZE: Size = { width: TRANSFORM_WIDTH, height: HEAD + FOOT };

/** Room between a new card and its neighbours in the same layer. */
const APART = 40;
/** How far a wire may be let go beside the height of its handle and still be meant to run straight. */
const LEVEL = 2 * GRID;

/** The box of a new card whose input is at a point. */
export const draftBox = (at: Point, vertical: boolean): Box => ({
  x: vertical ? at.x - DRAFT_SIZE.width / 2 : at.x,
  y: vertical ? at.y : at.y - DRAFT_SIZE.height / 2,
  ...DRAFT_SIZE,
});

/** Where the input of a new card goes when a wire is let go: on the grid, and level with its handle if it nearly is. */
export function landing(pointer: Point, from: Point, vertical: boolean): Point {
  const cross = vertical ? "x" : "y";
  const at = { x: snap(pointer.x), y: snap(pointer.y) };
  return Math.abs(pointer[cross] - from[cross]) <= LEVEL ? { ...at, [cross]: snap(from[cross]) } : at;
}

/** Where the input of a new card goes when nobody placed it: behind the card it reads, past what is already there. */
export function spotBehind(source: Box, others: Box[], vertical: boolean): Point {
  const cross = vertical ? "x" : "y";
  const breadth = vertical ? "width" : "height";
  const at: Point = vertical
    ? { x: source.x + source.width / 2, y: source.y + source.height + 2 * TURN }
    : { x: source.x + source.width + 2 * TURN, y: source.y + source.height / 2 };
  // From the near side to the far one, so that one pass finds the first gap that is wide enough.
  for (const other of others.toSorted((a, b) => a[cross] - b[cross])) {
    if (!overlap(draftBox(at, vertical), other)) continue;
    at[cross] = snap(other[cross] + other[breadth] + APART + DRAFT_SIZE[breadth] / 2);
  }
  return at;
}

const overlap = (a: Box, b: Box) =>
  a.x < b.x + b.width + GRID &&
  b.x < a.x + a.width + GRID &&
  a.y < b.y + b.height + GRID &&
  b.y < a.y + a.height + GRID;

/** The box that a point is in. */
export const boxAt = <T extends Box>(point: Point, boxes: T[]): T | undefined =>
  boxes.find(
    (box) => point.x >= box.x && point.x <= box.x + box.width && point.y >= box.y && point.y <= box.y + box.height,
  );

/** How far away a box may be for a point to be next to it. */
const NEAR = 200;

/** The box next to a point, if there is one. */
export function boxNear<T extends Box>(point: Point, boxes: T[]): T | undefined {
  const distance = (box: Box) =>
    Math.hypot(
      Math.max(box.x - point.x, 0, point.x - box.x - box.width),
      Math.max(box.y - point.y, 0, point.y - box.y - box.height),
    );
  const nearest = boxes.toSorted((a, b) => distance(a) - distance(b))[0];
  return nearest && distance(nearest) <= NEAR ? nearest : undefined;
}

/** How far a view has to move for a box to be inside of it. The near side wins when the box is too large. */
export function shiftInto(box: Box, view: Size, margin: number): Point {
  const along = (start: number, length: number, room: number) =>
    start < margin ? margin - start : Math.max(margin - start, Math.min(0, room - margin - (start + length)));
  return { x: along(box.x, box.width, view.width), y: along(box.y, box.height, view.height) };
}
