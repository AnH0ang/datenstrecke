export type Size = { width: number; height: number };
export type Point = { left: number; top: number };
export type Box = Point & Size;

/** Between a card and what it points at, with room for the line around that. */
const GAP = 14;
/** Between a card and the edge of the window. */
const EDGE = 16;

const between = (value: number, end: number) => Math.max(EDGE, Math.min(value, end - EDGE));

/** Moves a card back into the window. */
export const placeInside = ({ left, top }: Point, card: Size, view: Size): Point => ({
  left: between(left, view.width - card.width),
  top: between(top, view.height - card.height),
});

/** Where a card is when there is nothing to point at. */
export const placeCorner = (card: Size, view: Size): Point =>
  placeInside({ left: view.width, top: view.height }, card, view);

/** Where a card goes to stand beside a box without covering it. Undefined when no side has enough room. */
export function placeBeside(box: Box, card: Size, view: Size): Point | undefined {
  const right = box.left + box.width;
  const bottom = box.top + box.height;
  const middle = { left: box.left + (box.width - card.width) / 2, top: box.top + (box.height - card.height) / 2 };
  const wide = card.width + GAP + EDGE;
  const high = card.height + GAP + EDGE;
  const place =
    view.height - bottom >= high
      ? { left: middle.left, top: bottom + GAP }
      : box.top >= high
        ? { left: middle.left, top: box.top - GAP - card.height }
        : box.left >= wide
          ? { left: box.left - GAP - card.width, top: middle.top }
          : view.width - right >= wide
            ? { left: right + GAP, top: middle.top }
            : undefined;
  return place && placeInside(place, card, view);
}
