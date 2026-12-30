import { t } from "@lingui/core/macro";
import { queryOptions } from "@tanstack/react-query";

import { comparisonCreate, type ComparisonCreateOutput } from "@/shared/api";
import { word } from "@/shared/i18n";
import { count } from "@/shared/lib/format";

/** One of the two snapshots, with what is known about it before anything is compared. */
export type Side = { fingerprint: string; environment: string; rows: number | null; built_at: string };
/** Two snapshots of a dataset. `env` is the environment of the newer one. */
export type Compared = { project: string; env: string; node: string; before: Side; after: Side };
/** What names a row, and how exact numbers have to be. Without keys, the server finds them. */
export type Rules = { keys: string[] | null; tolerance: number };

export const RULES: Rules = { keys: null, tolerance: 0 };
type Column = ComparisonCreateOutput["columns"][number];
export type Kind = "changed" | "added" | "removed";

/** Snapshots never change, so an answer counts for as long as the page is open. */
export const comparisonOptions = ({ project, env, node, before, after }: Compared, rules: Rules = RULES) =>
  queryOptions<ComparisonCreateOutput>({
    queryKey: ["comparison", project, env, node, before.environment, before.fingerprint, after.fingerprint, rules],
    queryFn: async ({ signal }) =>
      (
        await comparisonCreate({
          path: { project, node },
          query: { env },
          body: {
            before: before.fingerprint,
            after: after.fingerprint,
            against: before.environment,
            keys: rules.keys,
            tolerance: rules.tolerance,
          },
          signal,
          throwOnError: true,
        })
      ).data,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });

const FIGURES = ["type", "nulls", "distinct", "min", "max", "mean", "std", "median"] as const;

/** Whether anything about a column is different. Where its values are not compared, its statistics have to tell. */
export function isDifferent({ name, before, after, differ }: Column, keys: string[] = []): boolean {
  if (!before || !after || before.type !== after.type || differ) return true;
  // Rows that came or went change the statistics of every column, which says nothing about the column itself.
  return differ === null && !keys.includes(name) && FIGURES.some((figure) => before[figure] !== after[figure]);
}

/** What is new, gone or of another type comes first, and then what differs in the most rows. */
export function columnsRanked(columns: Column[]): Column[] {
  const rank = ({ before, after, differ }: Column) =>
    !after ? 4 : !before ? 3 : before.type !== after.type ? 2 : differ ? 1 : 0;
  return columns.toSorted((a, b) => rank(b) - rank(a) || (b.differ ?? 0) - (a.differ ?? 0));
}

/** Which rows are different: "12 changed, 3 added", or none. */
export function summary({ rows }: ComparisonCreateOutput): string {
  if (!rows) return t`Nothing names a row`;
  const parts = (["changed", "added", "removed"] as const).filter((kind) => rows[kind]);
  return parts.map((kind) => `${count(rows[kind])} ${word(kind)}`).join(", ") || t`None`;
}
