/** The scores of a model that finds anomalies, as the page shows them. */

import { t } from "@lingui/core/macro";

import type { Anomalies, StrangeRow } from "@/shared/api";
import { figure } from "@/shared/lib/format";

export type Bin = { from: number; to: number; count: number; marked: "all" | "some" | "none" };

/** The bars of the histogram. The limit usually lies inside one of them, which then holds rows of both kinds. */
export const binsOf = ({ edges, counts, limit }: Pick<Anomalies, "edges" | "counts" | "limit">): Bin[] =>
  counts.map((count, index) => {
    const [from = 0, to = 0] = [edges[index], edges[index + 1]];
    return { from, to, count, marked: from >= limit ? "all" : to > limit ? "some" : "none" };
  });

/** Where a score lies between the lowest and the highest one, from 0 to 1. */
export function placeOf(score: number, edges: number[]): number {
  const [low = 0, high = 1] = [edges[0], edges.at(-1)];
  return high > low ? Math.min(Math.max((score - low) / (high - low), 0), 1) : 0;
}

/** The reasons of a row with numbers in as many digits as help to read them. The row itself has all of them. */
export const reasonsShow = ({ reasons, values }: Pick<StrangeRow, "reasons" | "values">): StrangeRow["reasons"] =>
  reasons.map((reason) => {
    const value = values[reason.feature];
    return typeof value === "number" ? { ...reason, value: figure(value) } : reason;
  });

/** What speaks for a strange row, the strongest first. What makes it look usual is left for the details. */
export const reasonsTell = (reasons: StrangeRow["reasons"]): string =>
  reasons
    .filter((reason) => reason.effect > 0)
    .map(({ feature, value }) => (value === null ? t`${feature} is empty` : `${feature} = ${value}`))
    .join(", ");
