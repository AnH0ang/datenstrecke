import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "cn";
import { ArrowDownIcon, ArrowUpIcon } from "lucide-react";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import type { Cell, Grid } from "@/shared/lib/arrow";

const ROW = 32;
const number = new Intl.NumberFormat("en", { maximumFractionDigits: 6 });

export type Sort = { column: string; down: boolean };

type Props = {
  grid: Grid;
  /** Sorts all rows of the dataset. Without it, a click on a header sorts the rows that are shown. */
  sorting?: { sort: Sort | null; onSort: (sort: Sort | null) => void };
  /** Columns to point out, such as the ones a step has added. */
  marked?: Set<string>;
  /** Wraps the header of a column, for example with a menu. */
  header?: (column: string, type: string, content: ReactNode) => ReactNode;
  className?: string;
};

function compare(a: Cell, b: Cell): number {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return a < b ? -1 : 1;
}

function CellValue({ value }: { value: Cell }) {
  if (value === null) return <span className="text-muted-foreground/60">null</span>;
  if (typeof value === "number") return number.format(value);
  return String(value);
}

/** Rows with virtual scrolling. */
export function DataTable({ grid, sorting, marked, header, className }: Props) {
  const scroll = useRef<HTMLDivElement>(null);
  const [own, setOwn] = useState<Sort | null>(null);
  const { sort, onSort } = sorting ?? { sort: own, onSort: setOwn };
  const sorted = Boolean(sorting);
  const rows = useMemo(() => {
    const index = grid.columns.findIndex((column) => column.name === sort?.column);
    if (sorted || !sort || index < 0) return grid.rows;
    const sign = sort.down ? -1 : 1;
    return grid.rows.toSorted((a, b) => sign * compare(a[index] ?? null, b[index] ?? null));
  }, [grid, sort, sorted]);
  const virtual = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroll.current,
    estimateSize: () => ROW,
    overscan: 12,
  });
  useEffect(() => {
    // Another page starts at its first row. A preview keeps its place, because it shows the same rows once more.
    if (sorted) scroll.current?.scrollTo({ top: 0 });
  }, [grid, sorted]);
  const items = virtual.getVirtualItems();
  const [first, last] = [items[0], items.at(-1)];
  const toggle = (column: string) =>
    onSort(sort?.column !== column ? { column, down: false } : sort.down ? null : { column, down: true });
  return (
    <div ref={scroll} className={cn("overflow-auto", className)} tabIndex={0} role="region" aria-label="Rows">
      <table className="w-full border-separate border-spacing-0 font-mono text-xs">
        <thead className="sticky top-0 z-10 bg-secondary text-secondary-foreground">
          <tr>
            {grid.columns.map((column) => {
              const content = (
                <button
                  type="button"
                  className="flex w-full items-center gap-1.5 text-left"
                  onClick={() => toggle(column.name)}
                  title={sorted ? "Sort all rows" : "Sort the rows shown"}
                >
                  <span className="min-w-0">
                    <span className={cn("block truncate font-bold", marked?.has(column.name) && "text-info-ink")}>
                      {column.name}
                    </span>
                    <span className="block font-sans text-[11px] font-normal text-muted-foreground">
                      {column.type}
                      {marked?.has(column.name) && " · new"}
                    </span>
                  </span>
                  {sort?.column === column.name &&
                    (sort.down ? <ArrowDownIcon className="size-3" /> : <ArrowUpIcon className="size-3" />)}
                </button>
              );
              return (
                <th
                  key={column.name}
                  aria-sort={sort?.column === column.name ? (sort.down ? "descending" : "ascending") : "none"}
                  className="max-w-72 border-r-1 border-b px-3 py-1.5 text-left whitespace-nowrap last:border-r-0"
                >
                  {header ? header(column.name, column.type, content) : content}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {first && first.start > 0 && <tr style={{ height: first.start }} />}
          {items.map((item) => (
            <tr key={item.key} style={{ height: ROW }} className="hover:bg-accent">
              {rows[item.index]?.map((value, index) => (
                <td
                  key={grid.columns[index]?.name}
                  // A long text is cut off, so it can be read by pointing at it.
                  title={typeof value === "string" && value.length > 30 ? value : undefined}
                  className={cn(
                    "max-w-72 truncate border-r-1 border-b-1 border-border/20 px-3 whitespace-nowrap last:border-r-0",
                    grid.columns[index]?.numeric && "text-right tabular-nums",
                  )}
                >
                  <CellValue value={value} />
                </td>
              ))}
            </tr>
          ))}
          {last && last.end < virtual.getTotalSize() && <tr style={{ height: virtual.getTotalSize() - last.end }} />}
        </tbody>
      </table>
      {rows.length === 0 && <p className="p-6 text-center text-sm text-muted-foreground">No rows</p>}
    </div>
  );
}
