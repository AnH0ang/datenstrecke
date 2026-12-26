import type { Point } from "@/shared/lib/layout";

/** How far a wire runs straight out of a handle before it turns. */
const STUB = 8;

/**
 * The points of a wire that follows the way the layout found. The way was computed before the cards snapped to
 * the grid, so its two ends are put where the handles are now, and its first and last turn keep clear of the cards.
 * Null when there is no way to follow, as for a wire that runs backwards: it is drawn as a plain step.
 */
export function wireWay(source: Point, target: Point, route: Point[] | undefined, vertical: boolean): Point[] | null {
  if (!route) return null;
  const [main, cross] = vertical ? (["y", "x"] as const) : (["x", "y"] as const);
  if (target[main] - source[main] < 2 * STUB) return null;
  const bends = route.slice(1, -1).map((point) => ({ ...point }));
  // Orthogonal ways between two opposite sides turn an even number of times.
  if (bends.length % 2) return null;
  const [first, second, beforeLast, last] = [bends[0], bends[1], bends.at(-2), bends.at(-1)];
  if (!first || !second || !beforeLast || !last) {
    if (source[cross] === target[cross]) return [source, target];
    // Straight for the layout, but one of the two cards snapped away: one step in the middle.
    const middle = (source[main] + target[main]) / 2;
    const [down, up] = [{ ...source }, { ...target }];
    down[main] = up[main] = middle;
    return [source, down, up, target];
  }
  first[main] = second[main] = Math.max(first[main], source[main] + STUB);
  first[cross] = source[cross];
  beforeLast[main] = last[main] = Math.min(last[main], target[main] - STUB);
  last[cross] = target[cross];
  return [source, ...bends, target];
}

const distance = (a: Point, b: Point) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y);

/** An SVG path through the points with rounded corners, and the point half way along it. */
export function wirePath(points: Point[], radius = 10): [path: string, x: number, y: number] {
  // A stretch without length has no direction to round a corner with.
  const way = points.filter((point, at) => at === 0 || distance(point, points[at - 1]!) > 0);
  const [start, ...rest] = way;
  if (!start) return ["", 0, 0];
  const towards = (from: Point, to: Point, by: number) => {
    const length = distance(from, to) || 1;
    return { x: from.x + ((to.x - from.x) / length) * by, y: from.y + ((to.y - from.y) / length) * by };
  };
  let path = `M ${start.x} ${start.y}`;
  rest.forEach((point, at) => {
    const [before, after] = [way[at]!, way[at + 2]];
    if (!after) return void (path += ` L ${point.x} ${point.y}`);
    const round = Math.min(radius, distance(before, point) / 2, distance(point, after) / 2);
    const [into, out] = [towards(point, before, round), towards(point, after, round)];
    path += ` L ${into.x} ${into.y} Q ${point.x} ${point.y} ${out.x} ${out.y}`;
  });
  const total = way.slice(1).reduce((sum, point, at) => sum + distance(way[at]!, point), 0);
  let left = total / 2;
  for (const [at, point] of way.slice(1).entries()) {
    const length = distance(way[at]!, point);
    if (left <= length) return [path, ...Object.values(towards(way[at]!, point, left))] as [string, number, number];
    left -= length;
  }
  return [path, start.x, start.y];
}
