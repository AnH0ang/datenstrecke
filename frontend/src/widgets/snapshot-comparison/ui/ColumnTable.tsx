import { cn } from "cn";
import { ArrowRightIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import type { ComparisonCreateOutput } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { count, figure, share } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { columnsRanked, isDifferent } from "../model/comparison";

type Column = ComparisonCreateOutput["columns"][number];
type Stats = NonNullable<Column["after"]>;
type Props = {
  found: ComparisonCreateOutput;
  /** The column whose rows are shown below. */
  chosen: string;
  onChoose: (column: string) => void;
};

const typeOf = (type: string) => type.split("(")[0] ?? type;
const value = (item: unknown) =>
  typeof item === "number" ? figure(item) : typeof item === "string" ? item.slice(0, 19) : "–";
const FIGURES: { title: string; of: (stats: Stats, rows: number) => string }[] = [
  { title: "Nulls", of: (stats, rows) => share(stats.nulls, rows) },
  { title: "Distinct", of: (stats) => (stats.distinct === null ? "–" : count(stats.distinct)) },
  { title: "Mean", of: (stats) => value(stats.mean) },
  { title: "Smallest", of: (stats) => value(stats.min) },
  { title: "Largest", of: (stats) => value(stats.max) },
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
        <h3 className="text-sm font-bold">Columns</h3>
        {different.length > 0 && different.length < ranked.length && (
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            aria-label="Which columns"
            value={all ? "all" : "different"}
            onValueChange={(next) => next && setAll(next === "all")}
          >
            <ToggleGroupItem value="different">Different {different.length}</ToggleGroupItem>
            <ToggleGroupItem value="all">All {ranked.length}</ToggleGroupItem>
          </ToggleGroup>
        )}
      </div>
      <Table className="border-t">
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">Column</TableHead>
            <TableHead>Type</TableHead>
            <TableHead>Equal values</TableHead>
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
            title="Show the rows in which it is different"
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
        <Before was={before && after && before.type !== after.type ? typeOf(before.type) : null}>
          <Badge variant="outline" className="font-normal">
            {typeOf((after ?? before)?.type ?? "")}
          </Badge>
        </Before>
      </TableCell>
      <TableCell>
        {!before ? (
          <StatusBadge tone="success">New</StatusBadge>
        ) : !after ? (
          <StatusBadge tone="destructive">Gone</StatusBadge>
        ) : found.rows?.keys.includes(name) ? (
          <span className="text-muted-foreground">Key</span>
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
    <span className="flex items-center gap-2" title={`${count(differ)} of ${count(both)} rows are different`}>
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
      <ArrowRightIcon className="size-3 shrink-0 text-muted-foreground" aria-label="now" />
      <span>{children}</span>
    </span>
  );
