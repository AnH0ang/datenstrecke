import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "cn";
import { ArrowDownIcon, ArrowUpIcon } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";

import type { ProfileRunOutput } from "@/shared/api";
import { useSpacing } from "@/shared/lib/appearance";
import type { Cell, Grid } from "@/shared/lib/arrow";

import { cellText } from "../model/view";
import { type ColumnProfile, ColumnSummary } from "./ColumnSummary";

const TURNS: Record<string, [rows: number, columns: number]> = {
  ArrowDown: [1, 0],
  ArrowUp: [-1, 0],
  PageDown: [10, 0],
  PageUp: [-10, 0],
  ArrowRight: [0, 1],
  ArrowLeft: [0, -1],
};

export type Sort = { column: string; down: boolean };
export type ColumnHead = { name: string; type: string; profile: ColumnProfile | undefined };
/** A cell that was clicked, with its place on the screen. */
export type PickedCell = { column: string; type: string; value: Cell; at: DOMRect };

type Props = {
  grid: Grid;
  /** Sorts all rows of the dataset. Without it, a click on a header sorts the rows that are shown. */
  sorting?: { sort: Sort | null; onSort: (sort: Sort | null) => void };
  /** Columns to point out, such as the ones a step has added. */
  marked?: Set<string>;
  /** What the columns hold, shown above them. */
  profile?: ProfileRunOutput | undefined;
  /** Whether that is still from other rows, until the new ones are counted. */
  outdated?: boolean;
  /** Wraps the header of a column, for example with a menu. */
  header?: (column: ColumnHead, content: ReactNode) => ReactNode;
  /** Makes the cells clickable. The arrow keys move between them, and Enter clicks. */
  onCell?: ((cell: PickedCell) => void) | undefined;
  className?: string;
};

function compare(a: Cell, b: Cell): number {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return a < b ? -1 : 1;
}

/** Rows with virtual scrolling. */
export function DataTable({ grid, sorting, marked, profile, outdated = false, header, onCell, className }: Props) {
  const scroll = useRef<HTMLDivElement>(null);
  const id = useId();
  const [own, setOwn] = useState<Sort | null>(null);
  const { sort, onSort } = sorting ?? { sort: own, onSort: setOwn };
  const sorted = Boolean(sorting);
  const [active, setActive] = useState<[row: number, column: number] | null>(null);
  const profiles = useMemo(() => new Map(profile?.columns.map((column) => [column.name, column])), [profile]);
  const rows = useMemo(() => {
    const index = grid.columns.findIndex((column) => column.name === sort?.column);
    if (sorted || !sort || index < 0) return grid.rows;
    const sign = sort.down ? -1 : 1;
    return grid.rows.toSorted((a, b) => sign * compare(a[index] ?? null, b[index] ?? null));
  }, [grid, sort, sorted]);
  const height = useSpacing(8);
  const virtual = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroll.current,
    estimateSize: () => height,
    overscan: 12,
  });
  useEffect(() => virtual.measure(), [virtual, height]);
  useEffect(() => {
    // Another page starts at its first row. A preview keeps its place, because it shows the same rows once more.
    if (sorted) scroll.current?.scrollTo({ top: 0 });
  }, [grid, sorted]);
  const items = virtual.getVirtualItems();
  const [first, last] = [items[0], items.at(-1)];
  const toggle = (column: string) =>
    onSort(sort?.column !== column ? { column, down: false } : sort.down ? null : { column, down: true });

  const cellId = (row: number, column: number) => `${id}-${row}-${column}`;
  const pick = (row: number, index: number, cell: Element | null) => {
    const column = grid.columns[index];
    const value = rows[row]?.[index];
    if (!onCell || !cell || !column || value === undefined) return;
    onCell({ column: column.name, type: column.type, value, at: cell.getBoundingClientRect() });
  };
  const keys = (event: KeyboardEvent) => {
    if (event.target !== event.currentTarget) return;
    if ((event.key === "Enter" || event.key === " ") && active) {
      event.preventDefault();
      pick(...active, document.getElementById(cellId(...active)));
    }
    const turn = TURNS[event.key];
    if (!turn || !rows.length) return;
    event.preventDefault();
    const inside = (value: number, size: number) => Math.min(Math.max(value, 0), size - 1);
    const next: [number, number] = active
      ? [inside(active[0] + turn[0], rows.length), inside(active[1] + turn[1], grid.columns.length)]
      : [first?.index ?? 0, 0];
    setActive(next);
    virtual.scrollToIndex(next[0]);
    requestAnimationFrame(() =>
      document.getElementById(cellId(...next))?.scrollIntoView({ block: "nearest", inline: "nearest" }),
    );
  };

  return (
    <div
      ref={scroll}
      className={cn("overflow-auto outline-none", className)}
      {...(onCell ? {} : { tabIndex: 0, role: "region", "aria-label": t`Rows` })}
    >
      <table
        className="group/rows w-full border-separate border-spacing-0 font-mono text-xs outline-none"
        {...(onCell
          ? {
              role: "grid",
              tabIndex: 0,
              "aria-label": t`Rows`,
              "aria-rowcount": rows.length,
              "aria-activedescendant": active ? cellId(...active) : undefined,
              onKeyDown: keys,
            }
          : {})}
      >
        <thead className="sticky top-0 z-10 bg-secondary text-secondary-foreground">
          <tr>
            {grid.columns.map((column) => {
              const order = sort?.column === column.name ? (sort.down ? "descending" : "ascending") : "none";
              const found = profiles.get(column.name);
              const content = (
                <button
                  type="button"
                  className="flex w-full items-center gap-1.5 text-left"
                  onClick={() => toggle(column.name)}
                  title={sorted ? t`Sort all rows` : t`Sort the rows shown`}
                >
                  <span className="min-w-0">
                    <span className={cn("block truncate font-bold", marked?.has(column.name) && "text-info-ink")}>
                      {column.name}
                    </span>
                    <span className="block font-sans text-[0.6875rem] font-normal text-muted-foreground">
                      {column.type}
                      {marked?.has(column.name) && ` · ${t`new`}`}
                    </span>
                  </span>
                  {order === "descending" && <ArrowDownIcon className="size-3" />}
                  {order === "ascending" && <ArrowUpIcon className="size-3" />}
                </button>
              );
              return (
                <th
                  key={column.name}
                  aria-sort={order}
                  className="max-w-72 border-r-1 border-b px-3 py-1.5 text-left align-top whitespace-nowrap last:border-r-0"
                >
                  {header
                    ? header({ name: column.name, type: column.type, profile: outdated ? undefined : found }, content)
                    : content}
                  {found && (
                    <span className={cn("block", outdated && "opacity-50")}>
                      <ColumnSummary column={found} total={profile?.rows ?? 0} />
                    </span>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {first && first.start > 0 && <tr style={{ height: first.start }} />}
          {items.map((item) => (
            <tr key={item.key} style={{ height }} className="hover:bg-accent">
              {rows[item.index]?.map((value, index) => (
                <td
                  key={grid.columns[index]?.name}
                  id={onCell && cellId(item.index, index)}
                  onClick={
                    onCell &&
                    ((event) => {
                      // Somebody who marks a text to copy it wants no menu.
                      if (String(getSelection())) return;
                      setActive([item.index, index]);
                      pick(item.index, index, event.currentTarget);
                    })
                  }
                  // A long text is cut off, so it can be read by pointing at it.
                  title={typeof value === "string" && value.length > 30 ? value : undefined}
                  className={cn(
                    "max-w-72 truncate border-r-1 border-b-1 border-border/20 px-3 whitespace-nowrap last:border-r-0",
                    grid.columns[index]?.numeric && "text-right tabular-nums",
                    // Below the header, which stays on top while the rows scroll.
                    onCell && "cursor-pointer scroll-mt-28 hover:inset-ring-2 hover:inset-ring-main",
                    active?.[0] === item.index &&
                      active[1] === index &&
                      "group-focus-visible/rows:inset-ring-2 group-focus-visible/rows:inset-ring-ring",
                  )}
                >
                  {value === null ? <span className="text-muted-foreground/60">null</span> : cellText(value)}
                </td>
              ))}
            </tr>
          ))}
          {last && last.end < virtual.getTotalSize() && <tr style={{ height: virtual.getTotalSize() - last.end }} />}
        </tbody>
      </table>
      {rows.length === 0 && (
        <p className="p-6 text-center text-sm text-muted-foreground">
          <Trans>No rows</Trans>
        </p>
      )}
    </div>
  );
}
