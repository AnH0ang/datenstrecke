/** Which value of a row of the comparison is the best one. */
import { LOWER } from "@/widgets/evaluation-report";

export function bestOf(metric: string, values: (number | undefined)[]): number | null {
  const known = values.filter((value) => value !== undefined);
  if (known.length < 2) return null;
  const best = LOWER.has(metric) ? Math.min(...known) : Math.max(...known);
  // When all are the same, none is better.
  return known.every((value) => Math.abs(value - best) < 0.0005) ? null : best;
}
