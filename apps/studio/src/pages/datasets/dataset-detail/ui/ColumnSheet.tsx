import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  ChartColumnIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  GitForkIcon,
  ListFilterIcon,
  WaypointsIcon,
} from "lucide-react";

import { columnKind, type Filter, typeShort } from "@/entities/dataset";
import type { Column } from "@/shared/api";
import { IconButton, MarkdownLine } from "@/shared/kit";
import { count, figure, share } from "@/shared/lib/format";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Histogram } from "@/widgets/data-table";
import { valueText } from "./SchemaCard";

type Props = {
  columns: Column[];
  /** The name of the column whose profile is open. */
  open: string | null;
  onOpen: (name: string | null) => void;
  described: Record<string, string>;
  total: number;
  onChart: (column: Column) => void;
  /** Shows the rows that fit. */
  onFilter: (filter: Filter) => void;
  onRelations: (column: Column) => void;
  /** Shows where the column comes from. An older snapshot has no way to follow. */
  onLineage?: ((column: Column) => void) | undefined;
};

/** Everything that is known about one column. The arrows go on to the next one. */
export function ColumnSheet({
  columns,
  open,
  onOpen,
  described,
  total,
  onChart,
  onFilter,
  onRelations,
  onLineage,
}: Props) {
  const at = columns.findIndex((column) => column.name === open);
  const column = columns[at];
  return (
    <Sheet open={Boolean(column)} onOpenChange={(next) => !next && onOpen(null)}>
      <SheetContent
        className="w-full gap-0 overflow-y-auto sm:max-w-md"
        onOpenAutoFocus={(event) => {
          // The first button would take the focus and open its hint.
          event.preventDefault();
          (event.currentTarget as HTMLElement).focus();
        }}
      >
        {column && (
          <>
            <SheetHeader className="pr-24">
              <SheetTitle className="flex items-center gap-2">
                <span className="truncate font-mono">{column.name}</span>
                <Badge variant="outline" className="font-normal">
                  {typeShort(column.type)}
                </Badge>
              </SheetTitle>
              <SheetDescription>
                <MarkdownLine text={described[column.name] ?? t`Column ${at + 1} of ${columns.length}`} />
              </SheetDescription>
              <div className="absolute top-3 right-12 flex">
                <IconButton
                  label={t`Previous column`}
                  disabled={at === 0}
                  onClick={() => onOpen(columns[at - 1]?.name ?? null)}
                >
                  <ChevronLeftIcon />
                </IconButton>
                <IconButton
                  label={t`Next column`}
                  disabled={at === columns.length - 1}
                  onClick={() => onOpen(columns[at + 1]?.name ?? null)}
                >
                  <ChevronRightIcon />
                </IconButton>
              </div>
            </SheetHeader>
            <div className="space-y-6 p-5">
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => onChart(column)}>
                  <ChartColumnIcon /> <Trans>Chart</Trans>
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onFilter({ column: column.name, op: "not_null", value: "" })}
                >
                  <ListFilterIcon /> <Trans>Filter rows</Trans>
                </Button>
                {columnKind(column.type) !== "nested" && (
                  <Button size="sm" variant="outline" onClick={() => onRelations(column)}>
                    <WaypointsIcon /> <Trans>Correlations</Trans>
                  </Button>
                )}
                {onLineage && (
                  <Button size="sm" variant="outline" onClick={() => onLineage(column)}>
                    <GitForkIcon /> <Trans>Lineage</Trans>
                  </Button>
                )}
              </div>
              <Shape column={column} total={total} onFilter={onFilter} />
              <Figures title={t`Values`} items={counted(column, total)} />
              {column.median !== null && <Figures title={t`Spread`} items={spread(column)} />}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

type Item = [name: string, value: string, hint?: string];

function counted(column: Column, total: number): Item[] {
  const items: Item[] = [
    [t`Rows`, count(total)],
    [t`Nulls`, count(column.nulls), share(column.nulls, total)],
  ];
  if (column.distinct !== null) items.push([t`Distinct`, count(column.distinct), share(column.distinct, total)]);
  if (column.zeros !== null) items.push([t`Zeros`, count(column.zeros), share(column.zeros, total)]);
  if (column.outliers !== null) items.push([t`Outliers`, count(column.outliers), share(column.outliers, total)]);
  // Numbers have their ends in the spread.
  if (column.median === null && column.min !== null && column.min !== undefined)
    items.push([t`First`, valueText(column.min)], [t`Last`, valueText(column.max)]);
  return items;
}

const known = (value: number | null) => (value === null ? "–" : figure(value));

const spread = (column: Column): Item[] => [
  [t`Smallest`, valueText(column.min)],
  [t`5% are below`, known(column.q05)],
  [t`25% are below`, known(column.q25)],
  [t`Median`, known(column.median)],
  [t`75% are below`, known(column.q75)],
  [t`95% are below`, known(column.q95)],
  [t`Largest`, valueText(column.max)],
  [t`Mean`, known(column.mean)],
  [t`Standard deviation`, known(column.std)],
];

const Figures = ({ title, items }: { title: string; items: Item[] }) => (
  <section>
    <h3 className="mb-1 text-sm font-bold">{title}</h3>
    <dl className="text-sm">
      {items.map(([name, value, hint]) => (
        <div key={name} className="flex items-baseline gap-3 border-b border-border/20 py-1.5">
          <dt className="text-muted-foreground">{name}</dt>
          <dd className="ml-auto truncate font-mono text-[0.8125rem] tabular-nums">{value}</dd>
          {hint && <dd className="w-14 text-right text-xs text-muted-foreground tabular-nums">{hint}</dd>}
        </div>
      ))}
    </dl>
  </section>
);

type ShapeProps = { column: Column; total: number; onFilter: (filter: Filter) => void };

/** How the values are spread: bins for numbers and times, a ranking for text. */
function Shape({ column, total, onFilter }: ShapeProps) {
  if (!column.histogram.length) return null;
  const kind = columnKind(column.type);
  if (kind === "text" || kind === "boolean") {
    const shown = column.histogram.reduce((sum, bin) => sum + bin.count, 0);
    const left = total - column.nulls - shown;
    return (
      <section>
        <h3 className="mb-2 text-sm font-bold">
          <Trans>Most frequent values</Trans>
        </h3>
        <ul className="space-y-1">
          {column.histogram.map((bin) => (
            <li key={bin.label}>
              <button
                type="button"
                title={t`Show the rows with this value`}
                className="relative flex w-full items-center gap-3 overflow-hidden rounded-sm px-2 py-1 text-left text-sm hover:bg-accent"
                onClick={() => onFilter({ column: column.name, op: "eq", value: bin.label })}
              >
                <span
                  className="absolute inset-y-0 left-0 rounded-sm bg-chart-2/25"
                  style={{ width: `${(bin.count / Math.max(total, 1)) * 100}%` }}
                />
                <span className="relative truncate font-mono text-[0.8125rem]">{bin.label || t`(empty text)`}</span>
                <span className="relative ml-auto tabular-nums">{count(bin.count)}</span>
                <span className="relative w-14 text-right text-xs text-muted-foreground tabular-nums">
                  {share(bin.count, total)}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {left > 0 && (
          <p className="mt-2 px-2 text-xs text-muted-foreground">
            <Trans>{count(left)} rows have other values</Trans>
          </p>
        )}
      </section>
    );
  }
  return (
    <section>
      <h3 className="mb-2 text-sm font-bold">
        <Trans>Distribution</Trans>
      </h3>
      <Histogram column={column} total={total} className="h-32 w-full border-b" />
      <BoxStrip column={column} />
      <div className="mt-1 flex justify-between text-xs text-muted-foreground tabular-nums">
        <span>{valueText(column.min)}</span>
        <span>{valueText(column.max)}</span>
      </div>
    </section>
  );
}

/** The middle half of the values under the bins, on the same scale. */
function BoxStrip({ column: { min, max, q05, q25, median, q75, q95 } }: { column: Column }) {
  if (typeof min !== "number" || typeof max !== "number" || min >= max) return null;
  if (q05 === null || q25 === null || median === null || q75 === null || q95 === null) return null;
  const at = (value: number) => `${((value - min) / (max - min)) * 100}%`;
  return (
    <div
      className="relative mt-2 h-4"
      role="img"
      aria-label={t`Half of the values lie between ${figure(q25)} and ${figure(q75)}`}
    >
      <span
        className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-border"
        style={{ left: at(q05), right: `calc(100% - ${at(q95)})` }}
      />
      <span
        className="absolute inset-y-0.5 min-w-1 rounded-xs border bg-chart-2"
        style={{ left: at(q25), right: `calc(100% - ${at(q75)})` }}
      />
      <span className="absolute inset-y-0 w-0.75 bg-foreground" style={{ left: at(median) }} />
    </div>
  );
}
