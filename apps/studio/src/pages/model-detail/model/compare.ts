/** Metrics of a model without a target that only say what is there. More of it is neither better nor worse. */
export const COUNTS = new Set(["clusters", "anomalies", "share"]);

/** Which value of a row of the comparison is the best one. */
export function bestOf(values: (number | undefined)[], minimize: boolean): number | null {
  const known = values.filter((value) => value !== undefined);
  if (known.length < 2) return null;
  const best = minimize ? Math.min(...known) : Math.max(...known);
  // When all are the same, none is better.
  return known.every((value) => Math.abs(value - best) < 0.0005) ? null : best;
}
