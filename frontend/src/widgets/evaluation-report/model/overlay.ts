/** Curves that lie over each other, on one axis. */
import type { Point } from "./report";

const STEPS = 100;

/** The height of a curve at a place, on the straight line between its two nearest points. Null outside of it. */
export function heightAt(points: Point[], x: number): number | null {
  const next = points.findIndex((point) => (point[0] ?? 0) >= x);
  const [after, before] = [points[next], points[next - 1]];
  if (!after) return null;
  if (!before || after[0] === x) return after[0] === x || next > 0 ? (after[1] ?? null) : null;
  const [x0 = 0, y0 = 0] = before;
  const [x1 = 0, y1 = 0] = after;
  return x1 === x0 ? y1 : y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
}

/** One row per place on the axis with the height of every curve, so that a tooltip can show them side by side. */
export function overlay(curves: Point[][]): Record<string, number | null>[] {
  const places = curves.flatMap((points) => points.map((point) => point[0] ?? 0));
  const [low, high] = [Math.min(...places), Math.max(...places)];
  if (curves.length === 1) return (curves[0] ?? []).map(([x = 0, y = 0]) => ({ x, y0: y }));
  return Array.from({ length: STEPS + 1 }, (_, step) => {
    const x = low + ((high - low) * step) / STEPS;
    return { x, ...Object.fromEntries(curves.map((points, index) => [`y${index}`, heightAt(points, x)])) };
  });
}
