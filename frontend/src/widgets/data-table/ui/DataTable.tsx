import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "cn";
import { ArrowDownIcon, ArrowUpIcon } from "lucide-react";
import {
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { toast } from "sonner";

import type { ProfileRunOutput } from "@/shared/api";
import { useSpacing } from "@/shared/lib/appearance";
import type { Cell, Grid } from "@/shared/lib/arrow";

import { boxOf, boxSize, cellsCopy, type Place, type Range, rowsRange } from "../model/range";
import { ColumnName } from "./ColumnName";
import { type ColumnProfile, ColumnSummary } from "./ColumnSummary";
import { cellId, Row } from "./Row";
import { Selected } from "./Selected";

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
  /** Makes the cells clickable. Enter clicks the one that the arrow keys have moved to. */
  onCell?: ((cell: PickedCell) => void) | undefined;
  /** How many rows come before the first one, on another page. */
  offset?: number;
  className?: string;
};

function compare(a: Cell, b: Cell): number {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return a < b ? -1 : 1;
}

/** The cell under the pointer. The number of a row stands for all of its cells. */
function placeOf(event: { target: EventTarget }): { place: Place; whole: boolean } | null {
  const cell = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-row]") : null;
  if (!cell) return null;
  const { row, column } = cell.dataset;
  return { place: [Number(row), Number(column ?? 0)], whole: column === undefined };
}

/**
 * Rows with virtual scrolling. Cells are selected as in a spreadsheet: with the pointer, with the arrow keys and
 * Shift, or whole rows by their numbers. The usual key copies them.
 */
export function DataTable(props: Props) {
  const { grid, sorting, marked, profile, outdated = false, header, onCell, offset = 0, className } = props;
  const scroll = useRef<HTMLDivElement>(null);
  const table = useRef<HTMLTableElement>(null);
  const head = useRef<HTMLTableSectionElement>(null);
  const id = useId();
  const [own, setOwn] = useState<Sort | null>(null);
  const { sort, onSort } = sorting ?? { sort: own, onSort: setOwn };
  const sorted = Boolean(sorting);
  const profiles = useMemo(() => new Map(profile?.columns.map((column) => [column.name, column])), [profile]);
  const rows = useMemo(() => {
    const index = grid.columns.findIndex((column) => column.name === sort?.column);
    if (sorted || !sort || index < 0) return grid.rows;
    const sign = sort.down ? -1 : 1;
    return grid.rows.toSorted((a, b) => sign * compare(a[index] ?? null, b[index] ?? null));
  }, [grid, sort, sorted]);
  const [height, width] = [rows.length, grid.columns.length];

  const [chosen, setChosen] = useState<(Range & { of: Cell[][] }) | null>(null);
  /** How a drag began, until the button is let go. */
  const [drag, setDrag] = useState<{ whole: boolean; moved: boolean } | null>(null);
  // Other rows keep the place of the arrow keys, but not what was selected.
  const active = chosen && chosen.to[0] < height && chosen.to[1] < width ? chosen.to : null;
  const range: Range | null = active && { from: chosen?.of === rows ? chosen.from : active, to: active };
  const box = range && boxOf(range);
  const size = box ? boxSize(box) : { rows: 0, columns: 0 };
  const many = size.rows * size.columns > 1;
  const select = (next: Range) => setChosen({ ...next, of: rows });
  /** Goes on from where the selection began, or begins a new one. */
  const reach = (to: Place, extend: boolean): Range => ({ from: extend && range ? range.from : to, to });

  const spacing = useSpacing(8);
  const virtual = useVirtualizer({
    count: height,
    getScrollElement: () => scroll.current,
    estimateSize: () => spacing,
    overscan: 12,
  });
  useEffect(() => virtual.measure(), [virtual, spacing]);
  useEffect(() => {
    // Another page starts at its first row. A preview keeps its place, because it shows the same rows once more.
    if (sorted) scroll.current?.scrollTo({ top: 0 });
  }, [grid, sorted]);
  const items = virtual.getVirtualItems();
  const [first, last] = [items[0], items.at(-1)];
  const toggle = (column: string) =>
    onSort(sort?.column !== column ? { column, down: false } : sort.down ? null : { column, down: true });

  const pick = ([row, index]: Place) => {
    const cell = document.getElementById(cellId(id, row, index));
    const column = grid.columns[index];
    const value = rows[row]?.[index];
    if (!onCell || !cell || !column || value === undefined) return;
    onCell({ column: column.name, type: column.type, value, at: cell.getBoundingClientRect() });
  };
  const keys = (event: KeyboardEvent) => {
    if (event.target !== event.currentTarget || !height || !width) return;
    const mod = event.metaKey || event.ctrlKey;
    if (mod && event.key === "a") {
      event.preventDefault();
      return select({ from: [height - 1, width - 1], to: [0, 0] });
    }
    if (event.key === "Escape" && many && active) {
      event.stopPropagation();
      return select({ from: active, to: active });
    }
    if (event.key === " " && event.shiftKey && range) {
      event.preventDefault();
      return select(rowsRange(range, width));
    }
    if ((event.key === "Enter" || event.key === " ") && active && onCell) {
      event.preventDefault();
      return pick(active);
    }
    const turn = TURNS[event.key];
    if (!turn) return undefined;
    event.preventDefault();
    const inside = (value: number, most: number) => Math.min(Math.max(value, 0), most - 1);
    const next: Place = active
      ? [inside(active[0] + turn[0], height), inside(active[1] + turn[1], width)]
      : [first?.index ?? 0, 0];
    select(reach(next, event.shiftKey));
    // The header and the numbers of the rows stay in view, and cover what is scrolled below them.
    const [above, beside] = [head.current?.offsetHeight ?? 0, head.current?.querySelector("td")?.offsetWidth ?? 0];
    if (scroll.current) scroll.current.style.scrollPadding = `${above}px 0 0 ${beside}px`;
    virtual.scrollToIndex(next[0]);
    requestAnimationFrame(() =>
      document.getElementById(cellId(id, ...next))?.scrollIntoView({ block: "nearest", inline: "nearest" }),
    );
    return undefined;
  };

  const press = (event: PointerEvent) => {
    const found = placeOf(event);
    if (!found || event.button !== 0) return;
    // A text that is still marked would be copied in the place of the cells.
    getSelection()?.removeAllRanges();
    table.current?.focus({ preventScroll: true });
    const next = reach(found.place, event.shiftKey);
    select(found.whole ? rowsRange(next, width) : next);
    setDrag({ whole: found.whole, moved: false });
  };
  const over = (event: PointerEvent) => {
    const found = drag && placeOf(event);
    if (!found || !active || !(event.buttons & 1)) return;
    if (!drag.moved && found.place[0] === active[0] && (drag.whole || found.place[1] === active[1])) return;
    // Within one cell, a drag marks a part of its text. From the next cell on, it selects cells.
    getSelection()?.removeAllRanges();
    setDrag({ ...drag, moved: true });
    const next = reach(found.place, true);
    select(drag.whole ? rowsRange(next, width) : next);
  };
  useEffect(() => {
    if (!drag) return undefined;
    const end = () => setDrag(null);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
    return () => {
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
    };
  }, [drag]);
  const click = (event: MouseEvent) => {
    const found = placeOf(event);
    // Somebody who marks a text to copy it wants no menu.
    if (found && !found.whole && !event.shiftKey && !String(getSelection())) pick(found.place);
  };

  /** Gives the selected cells to the clipboard, with or without the names of their columns. */
  const copy = async (put: (text: string) => unknown, named = false) => {
    if (!box) return;
    try {
      await put(cellsCopy(grid.columns, rows, box, named));
      toast.success(t`${plural(size.rows * size.columns, { one: "# cell", other: "# cells" })} copied`);
    } catch {
      // A browser can refuse, and over plain HTTP it has no clipboard for a button.
      toast.error(t`The browser did not allow the copy. Use the keyboard instead`);
    }
  };
  const onCopy = useRef<(event: ClipboardEvent) => void>(undefined);
  onCopy.current = (event) => {
    if (!box || document.activeElement !== table.current || String(getSelection())) return;
    event.preventDefault();
    void copy((text) => event.clipboardData?.setData("text/plain", text));
  };
  useEffect(() => {
    // Without a marked text, the event of the key can go to the page and not to the table.
    const listen = (event: ClipboardEvent) => onCopy.current?.(event);
    document.addEventListener("copy", listen);
    return () => document.removeEventListener("copy", listen);
  }, []);

  return (
    <div ref={scroll} className={cn("overflow-auto", className)}>
      <table
        ref={table}
        // Its cells are selected with the keyboard.
        // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-to-interactive-role
        role="grid"
        tabIndex={0}
        aria-label={t`Rows`}
        aria-rowcount={height}
        aria-multiselectable
        aria-activedescendant={active ? cellId(id, ...active) : undefined}
        onKeyDown={keys}
        onPointerDown={press}
        // With Shift, the browser would mark the text up to here.
        onMouseDown={(event) => event.shiftKey && placeOf(event) && event.preventDefault()}
        onPointerOver={over}
        onClick={click}
        className={cn(
          "group/rows w-full border-separate border-spacing-0 font-mono text-xs outline-none",
          drag?.moved && "select-none",
        )}
      >
        <thead ref={head} className="sticky top-0 z-10 bg-secondary text-secondary-foreground">
          <tr>
            <td className="sticky left-0 z-1 w-px border-r-1 border-b bg-secondary">
              <span className="sr-only">{t`Row`}</span>
            </td>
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
                    <span className={cn("block font-bold", marked?.has(column.name) && "text-info-ink")}>
                      <ColumnName name={column.name} />
                    </span>
                    <span className="block font-sans text-[0.6875rem] font-normal text-muted-foreground">
                      {column.type}
                      {marked?.has(column.name) && ` · ${t`new`}`}
                    </span>
                  </span>
                  {order === "descending" && <ArrowDownIcon className="size-3 shrink-0" />}
                  {order === "ascending" && <ArrowUpIcon className="size-3 shrink-0" />}
                </button>
              );
              return (
                <th
                  key={column.name}
                  scope="col"
                  aria-sort={order}
                  className="border-r-1 border-b px-3 py-1.5 text-left align-top whitespace-nowrap last:border-r-0"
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
          {items.map(({ key, index }) => {
            const inside = many && box && index >= box.top && index <= box.bottom;
            return (
              <Row
                key={key}
                table={id}
                index={index}
                number={offset + index + 1}
                cells={rows[index] ?? []}
                columns={grid.columns}
                height={spacing}
                left={inside ? box.left : undefined}
                right={inside ? box.right : undefined}
                active={active?.[0] === index ? active[1] : undefined}
                clickable={onCell !== undefined}
              />
            );
          })}
          {last && last.end < virtual.getTotalSize() && <tr style={{ height: virtual.getTotalSize() - last.end }} />}
        </tbody>
      </table>
      {height === 0 && (
        <p className="p-6 text-center text-sm text-muted-foreground">
          <Trans>No rows</Trans>
        </p>
      )}
      <Selected
        size={many ? size : undefined}
        onCopy={(named) => void copy((text) => navigator.clipboard.writeText(text), named)}
      />
    </div>
  );
}
