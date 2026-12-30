import { t } from "@lingui/core/macro";
import { ArrowRightIcon } from "lucide-react";

import { count } from "@/shared/lib/format";

/** "1,200 → 1,180", or one number where nothing changed. */
export const RowsChanged = ({ before, after }: { before: number | null | undefined; after: number | null }) => {
  const now = after === null ? "–" : count(after);
  if (before === null || before === undefined || before === after) return <span className="tabular-nums">{now}</span>;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap tabular-nums">
      <span className="text-muted-foreground">{count(before)}</span>
      <ArrowRightIcon className="size-3 text-muted-foreground" aria-label={t`now`} />
      {now}
    </span>
  );
};
