/** The settings of a drift check, as the form edits them. */
import type { Value } from "@/entities/flow";

/** The bounds of single columns: name to settings. */
export const driftBounds = (value: unknown): [string, Value][] =>
  Object.entries((typeof value === "object" && value !== null ? value : {}) as Record<string, Value>).map(
    ([column, limits]) => [column, limits ?? {}],
  );

const ON_ITS_SCALE = new Set(["measure", "max_psi", "max", "warn"]);

/** A check with another measure. Its bounds were on another scale, so the usual ones count again. */
export function measureSet(value: Value, measure: string): Value {
  const rest = Object.fromEntries(Object.entries(value).filter(([name]) => !ON_ITS_SCALE.has(name)));
  return measure === "psi" ? { ...rest, max_psi: 0.2 } : { ...rest, measure };
}
