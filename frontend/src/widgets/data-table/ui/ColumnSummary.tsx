import { t } from "@lingui/core/macro";
import { memo } from "react";

import type { ProfileRunOutput } from "@/shared/api";
import { count, percent } from "@/shared/lib/format";

import { Histogram } from "./Histogram";

export type ColumnProfile = ProfileRunOutput["columns"][number];

/** How the values of a column are spread, above its rows. The table draws its header with every turn of the wheel. */
export const ColumnSummary = memo(function ColumnSummary({ column, total }: { column: ColumnProfile; total: number }) {
  const missing = total ? column.nulls / total : 0;
  // Null counts as a value of its own there, and it is told apart here.
  const values = (column.distinct ?? 0) - (column.nulls > 0 ? 1 : 0);
  // The most frequent values of a text tell nothing when each stands in one row.
  const told = column.mean !== null || column.histogram.some((bin) => bin.count > 1);
  const facts = [
    column.nulls > 0 && t`${missing < 0.01 ? `<${percent(0.01)}` : percent(Math.floor(missing * 100) / 100)} null`,
    values > 0 && (values === total && total > 1 ? t`unique` : t`${count(values)} distinct`),
  ].filter(Boolean);
  return (
    <span className="mt-1.5 block space-y-1 font-sans text-[0.6875rem] font-normal">
      <span className="block h-7">
        {told && <Histogram plain column={column} total={total} className="w-full min-w-24" />}
      </span>
      <span className="block text-muted-foreground">{facts.join(" · ") || "–"}</span>
    </span>
  );
});
