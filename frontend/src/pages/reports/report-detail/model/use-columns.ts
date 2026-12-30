import type { ReportItem } from "@/entities/report";

import { useDraftNumbers } from "./use-draft-numbers";

/** The smallest table of what an item reads, which tells its columns. */
const probeOf = ({ dataset, query }: ReportItem): ReportItem => ({
  type: "table",
  ...(query ? { query } : { dataset: dataset ?? "" }),
  rows: 1,
});

/** The columns of what these items read, each of them once, with the error of one that cannot be read. */
export function useColumns(items: ReportItem[]) {
  const probes = items.filter((item) => item.dataset || item.query).map(probeOf);
  const { answerOf, error, pending } = useDraftNumbers(probes);
  const answers = probes.flatMap((probe) => answerOf(probe) ?? []);
  const found = answers.flatMap((answer) => answer.table?.columns ?? []);
  const columns = [...new Map(found.map((column) => [column.name, column])).values()];
  return { columns, pending, error, problem: answers.find((answer) => answer.error)?.error };
}
