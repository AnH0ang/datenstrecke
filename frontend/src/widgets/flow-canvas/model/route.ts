import { GRID, type Point, TURN } from "@/shared/lib/layout";

/** How far a wire runs out of a handle before it turns. */
const STUB = 8;

/** Where a wire changes over to another line: how far along it does, and the line that it goes on along. */
type Turn = { at: number; to: number };

/**
 * An SVG path from handle to handle, and the point on it for a button. Two handles that are level get a straight
 * line, and any others one curve. Only a wire with a card in its way follows the route that the layout found around
 * it: straight along the cards, with a curve for each turn between them.
 *
 * Null for a wire that runs backwards, which has to get around its own two cards.
 */
export function wirePath(
  source: Point,
  target: Point,
  route: Point[] | undefined,
  vertical: boolean,
): [path: string, x: number, y: number] | null {
  const [main, cross] = vertical ? (["y", "x"] as const) : (["x", "y"] as const);
  const [start, end] = [source[main], target[main]];
  if (end - start < 2 * STUB) return null;
  const around = route && turnsOf(source, target, route, vertical);
  const turns = around ?? (source[cross] === target[cross] ? [] : [{ at: (start + end) / 2, to: target[cross] }]);
  const reach = around ? TURN : Infinity;

  const point = (along: number, line: number) => (vertical ? `${line} ${along}` : `${along} ${line}`);
  let [path, along, line] = [`M ${point(start, source[cross])}`, start, source[cross]];
  // The button sits half way along the longest straight stretch. A wire that is one curve has it in its middle.
  let button = { length: 0, at: (start + end) / 2, line: (source[cross] + target[cross]) / 2 };
  const straight = (to: number) => {
    if (to - along > button.length) button = { length: to - along, at: (along + to) / 2, line };
    if (to > along) path += ` L ${point(to, line)}`;
    along = to;
  };
  turns.forEach(({ at, to }, index) => {
    const [before, after] = [turns[index - 1], turns[index + 1]];
    const from = at - Math.min(reach, before ? (at - before.at) / 2 : at - start);
    const until = at + Math.min(reach, after ? (after.at - at) / 2 : end - at);
    const middle = (from + until) / 2;
    straight(from);
    path += ` C ${point(middle, line)} ${point(middle, to)} ${point(until, to)}`;
    [along, line] = [until, to];
  });
  straight(end);
  return vertical ? [path, button.line, button.at] : [path, button.at, button.line];
}

/**
 * The turns of a route, between where the two handles are now. The route was computed before the cards snapped to
 * the grid, so a line next to a handle is moved onto it. Null when the route does not lead forwards all the way.
 */
function turnsOf(source: Point, target: Point, route: Point[], vertical: boolean): Turn[] | null {
  const [main, cross] = vertical ? (["y", "x"] as const) : (["x", "y"] as const);
  const turns: Turn[] = [];
  route.slice(1).forEach((point, index) => {
    const before = route[index]!;
    if (Math.abs(point[cross] - before[cross]) < 0.5) return;
    const at = Math.min(Math.max(before[main], source[main] + STUB), target[main] - STUB);
    turns.push({ at, to: point[cross] });
  });
  if (turns.length > 1 && Math.abs(turns[0]!.to - source[cross]) <= GRID) turns.shift();
  if (turns.length > 1 && Math.abs(turns.at(-2)!.to - target[cross]) <= GRID) turns.pop();
  const last = turns.at(-1);
  if (!last || turns.some((turn, index) => index > 0 && turn.at <= turns[index - 1]!.at)) return null;
  last.to = target[cross];
  return turns;
}
