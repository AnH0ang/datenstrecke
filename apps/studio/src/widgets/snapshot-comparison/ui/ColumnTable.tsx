import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ArrowRightIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { columnsRanked, isDifferent } from "@/entities/comparison";
import { typeShort } from "@/entities/dataset";
import type { ComparisonCreateOutput } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { count, figure, share } from "@/shared/lib/format";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

type Column = ComparisonCreateOutput["columns"][number];
type Stats = NonNullable<Column["after"]>;
type Props = {
  found: ComparisonCreateOutput;
  /** The column whose rows are shown below. */
  chosen: string;
  onChoose: (column: string) => void;
};

const value = (item: unknown) =>
  typeof item === "number" ? figure(item) : typeof item === "string" ? item.slice(0, 19) : "–";
const FIGURES: { title: string; of: (stats: Stats, rows: number) => string }[] = [
  { title: t`Nulls`, of: (stats, rows) => share(stats.nulls, rows) },
  { title: t`Distinct`, of: (stats) => (stats.distinct === null ? "–" : count(stats.distinct)) },
  { title: t`Mean`, of: (stats) => value(stats.mean) },
  { title: t`Smallest`, of: (stats) => value(stats.min) },
  { title: t`Largest`, of: (stats) => value(stats.max) },
];

/** Every column with the share of equal values and the statistics of both snapshots. What differs comes first. */
export function ColumnTable({ found, chosen, onChoose }: Props) {
  const [all, setAll] = useState(false);
  const ranked = columnsRanked(found.columns);
  const different = ranked.filter((column) => isDifferent(column, found.rows?.keys));
  const shown = all || !different.length ? ranked : different;
  return (
    <section>
      <div className="flex min-h-12 items-center justify-between gap-3 px-5 py-2">
        <h3 className="text-sm font-bold">
          <Trans>Columns</Trans>
        </h3>
        {different.length > 0 && different.length < ranked.length && (
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            aria-label={t`Which columns`}
            value={all ? "all" : "different"}
            onValueChange={(next) => next && setAll(next === "all")}
          >
            <ToggleGroupItem value="different">
              <Trans>Different {different.length}</Trans>
            </ToggleGroupItem>
            <ToggleGroupItem value="all">
              <Trans>All {ranked.length}</Trans>
            </ToggleGroupItem>
          </ToggleGroup>
        )}
      </div>
      <Table className="border-t">
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">
              <Trans>Column</Trans>
            </TableHead>
            <TableHead>
              <Trans>Type</Trans>
            </TableHead>
            <TableHead>
              <Trans>Equal values</Trans>
            </TableHead>
            {FIGURES.map(({ title }) => (
              <TableHead key={title} className="text-right last:pr-5">
                {title}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((column) => (
            <Row key={column.name} column={column} found={found} chosen={chosen === column.name} onChoose={onChoose} />
          ))}
        </TableBody>
      </Table>
    </section>
  );
}

function Row({
  column,
  found,
  chosen,
  onChoose,
}: {
  column: Column;
  found: ComparisonCreateOutput;
  chosen: boolean;
  onChoose: (column: string) => void;
}) {
  const { name, before, after, differ } = column;
  const open = Boolean(differ);
  return (
    <TableRow
      className={cn(open && "cursor-pointer")}
      data-state={chosen ? "selected" : undefined}
      onClick={() => open && onChoose(name)}
    >
      <TableCell className="pl-5 font-mono text-[0.8125rem]">
        {open ? (
          // The row is only a larger target for the mouse. The keyboard and screen readers have this button.
          <button
            type="button"
            className="hover:underline"
            aria-pressed={chosen}
            title={t`Show the rows in which it is different`}
            onClick={(event) => {
              event.stopPropagation();
              onChoose(name);
            }}
          >
            {name}
          </button>
        ) : (
          name
        )}
      </TableCell>
      <TableCell>
        <Before was={before && after && before.type !== after.type ? typeShort(before.type) : null}>
          <Badge variant="outline" className="font-normal">
            {typeShort((after ?? before)?.type ?? "")}
          </Badge>
        </Before>
      </TableCell>
      <TableCell>
        {!before ? (
          <StatusBadge tone="success">
            <Trans>New</Trans>
          </StatusBadge>
        ) : !after ? (
          <StatusBadge tone="destructive">
            <Trans>Gone</Trans>
          </StatusBadge>
        ) : found.rows?.keys.includes(name) ? (
          <span className="text-muted-foreground">
            <Trans>Key</Trans>
          </span>
        ) : differ === null ? (
          <span className="text-muted-foreground">–</span>
        ) : (
          <Equal differ={differ} both={found.rows?.both ?? 0} />
        )}
      </TableCell>
      {FIGURES.map(({ title, of }) => {
        const [was, now] = [before && of(before, found.before), after && of(after, found.after)];
        return (
          <TableCell key={title} className="text-right tabular-nums last:pr-5">
            <Before was={was !== null && now !== null && was !== now ? was : null} end>
              {now ?? was}
            </Before>
          </TableCell>
        );
      })}
    </TableRow>
  );
}

/** How many of the rows in both snapshots have the same value. */
function Equal({ differ, both }: { differ: number; both: number }) {
  const same = both - differ;
  // What rounds to everything is not shown as everything.
  const text = !both ? "–" : !differ ? "100%" : same / both > 0.999 ? "> 99.9%" : share(same, both);
  return (
    <span className="flex items-center gap-2" title={t`${count(differ)} of ${count(both)} rows are different`}>
      <span className="h-2.5 w-16 overflow-hidden rounded-full border bg-warning" aria-hidden>
        <span className="block h-full bg-success" style={{ width: `${both ? (same / both) * 100 : 100}%` }} />
      </span>
      <span className="w-14 text-right tabular-nums">{text}</span>
    </span>
  );
}

/** The value of the older snapshot in front of the new one. */
const Before = ({ was, end, children }: { was: string | null; end?: boolean; children: ReactNode }) =>
  was === null ? (
    <>{children}</>
  ) : (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap", end && "justify-end")}>
      <span className="text-muted-foreground">{was}</span>
      <ArrowRightIcon className="size-3 shrink-0 text-muted-foreground" aria-label={t`now`} />
      <span>{children}</span>
    </span>
  );
