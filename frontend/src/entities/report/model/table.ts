/** What a table of a report says besides its rows, as it stands in the file. */
import { textOf } from "@/shared/lib/text";

import type { ReportItem } from "./report";

/** What can be taken of all rows of a column. */
export const TOTALS = ["sum", "mean", "median", "min", "max", "count", "distinct"] as const;
export type TotalMeasure = (typeof TOTALS)[number];
export type Total = { column: string; measure: TotalMeasure };

/** How a rule can compare a cell with its value. */
export const RULES = ["lt", "le", "gt", "ge", "eq", "ne"] as const;
export type Rule = (typeof RULES)[number];
export const COLORS = ["blue", "green", "yellow", "red"] as const;
export type Color = (typeof COLORS)[number];
/** Without a rule, every cell has a color, the stronger the higher its number is. */
export type CellColor = { column: string; op?: Rule; value?: string | number; color: Color };

export type Listing = { shares: string[]; totals: Total[]; subtotals: string; colors: CellColor[] };

const objects = (value: unknown) =>
  (Array.isArray(value) ? value : []).filter(
    (item): item is Record<string, unknown> & { column: string } =>
      typeof (item as { column?: unknown } | null)?.column === "string",
  );
const known = <Name extends string>(value: unknown, names: readonly Name[]) => names.find((name) => name === value);

/** The settings of a table. The engine says what is wrong with a file, so what is no setting is left out here. */
export function listingRead(item: ReportItem): Listing {
  return {
    shares: (Array.isArray(item.shares) ? item.shares : []).filter((name) => typeof name === "string"),
    totals: objects(item.totals).map(({ column, measure }) => ({ column, measure: known(measure, TOTALS) ?? "sum" })),
    subtotals: typeof item.subtotals === "string" ? item.subtotals : "",
    colors: objects(item.colors).map(({ column, op, value, color }) => {
      const rule = known(op, RULES);
      const compared = typeof value === "number" ? value : textOf(value);
      return { column, ...(rule ? { op: rule, value: compared } : {}), color: known(color, COLORS) ?? "blue" };
    }),
  };
}

/** The fields for a file. What the engine takes when nothing is said is left out. */
export const listingWrite = ({ shares, totals, subtotals, colors }: Listing) => ({
  shares,
  totals: totals.map(({ column, measure }) => (measure === "sum" ? { column } : { column, measure })),
  subtotals: totals.length ? subtotals : "",
  colors,
});

/** The columns that the settings name. */
export function listingColumns(item: ReportItem): string[] {
  const { shares, totals, subtotals, colors } = listingRead(item);
  return [...shares, ...[...totals, ...colors].map(({ column }) => column), ...(subtotals ? [subtotals] : [])];
}
