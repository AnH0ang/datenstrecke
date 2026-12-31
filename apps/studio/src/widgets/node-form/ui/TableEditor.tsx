import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { PlusIcon, XIcon } from "lucide-react";
import { type ClipboardEvent, type KeyboardEvent, useState } from "react";

import {
  CELL_TYPES,
  cellFits,
  cellsParse,
  type CellType,
  MOST_ROWS,
  type Table,
  tableRead,
  typeGuess,
} from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { Choice, TextInput } from "./inputs";

type Props = {
  table: Table;
  onChange: (table: Table) => void;
  disabled?: boolean | undefined;
  className?: string;
};
type Place = { row: number; at: number };

const columnOf = (table: Table, at: number) => table.rows.map((row) => row[at] ?? "");

/** A type that nobody chose goes along with what is typed. One that was chosen stays. */
function retyped(before: Table, after: Table): Table {
  return {
    ...after,
    columns: after.columns.map((column, at) => {
      const guessed = at >= before.columns.length || column.type === typeGuess(columnOf(before, at));
      return guessed ? { ...column, type: typeGuess(columnOf(after, at)) } : column;
    }),
  };
}

/** Writes cells into a table from a place on, and makes room for them. */
function filled(table: Table, { row, at }: Place, cells: string[][]): Table {
  const height = Math.min(Math.max(table.rows.length, row + cells.length), MOST_ROWS);
  const width = Math.max(table.columns.length, at + Math.max(...cells.map((line) => line.length)));
  const taken = new Set(table.columns.map((column) => column.name));
  const columns = Array.from({ length: width }, (_, index) => {
    const name = table.columns[index]?.name ?? fresh(taken);
    taken.add(name);
    return { name, type: table.columns[index]?.type ?? ("String" as CellType) };
  });
  const rows = Array.from({ length: height }, (_, line) =>
    columns.map((_, index) => cells[line - row]?.[index - at] ?? table.rows[line]?.[index] ?? ""),
  );
  return retyped(table, { columns, rows });
}

function fresh(taken: Set<string>): string {
  let number = taken.size + 1;
  while (taken.has(`column_${number}`)) number += 1;
  return `column_${number}`;
}

/**
 * A small table to type into. Enter goes down and Tab goes on, both into a new row at the end. Cells from a
 * spreadsheet can be pasted anywhere. Only the cell that is being written is a field, so a thousand rows stay quick.
 */
export function TableEditor({ table, onChange, disabled = false, className }: Props) {
  const { columns, rows } = table;
  const [active, setActive] = useState<Place | null>(null);
  const [text, setText] = useState("");
  const show = (place: Place | null, from: Table = table) => {
    setActive(place);
    setText(place ? (from.rows[place.row]?.[place.at] ?? "") : "");
  };
  /** Writes the open cell and goes on to another place. */
  const go = (next: Place | null) => {
    let after = table;
    if (active && text.trim() !== (rows[active.row]?.[active.at] ?? "")) after = filled(table, active, [[text.trim()]]);
    if (next && next.row >= after.rows.length && next.row < MOST_ROWS)
      after = { ...after, rows: [...after.rows, columns.map(() => "")] };
    if (after !== table) onChange(after);
    show(next && next.row >= 0 && next.row < after.rows.length ? next : null, after);
  };
  const press = (event: KeyboardEvent, { row, at }: Place) => {
    const { key, shiftKey } = event;
    const ahead = at + (shiftKey ? -1 : 1);
    const next: Record<string, Place | null> = {
      Enter: { row: row + (shiftKey ? -1 : 1), at },
      ArrowDown: { row: row + 1, at },
      ArrowUp: { row: row - 1, at },
      Tab:
        ahead < 0
          ? { row: row - 1, at: columns.length - 1 }
          : ahead < columns.length
            ? { row, at: ahead }
            : { row: row + 1, at: 0 },
    };
    if (key === "Escape") {
      event.stopPropagation();
      event.preventDefault();
      return show(null);
    }
    const to = next[key];
    if (!to || (key === "ArrowDown" && to.row >= rows.length)) return undefined;
    event.preventDefault();
    // An answer in a form is sent with Enter, and a cell is not.
    event.stopPropagation();
    return go(to);
  };
  const paste = (event: ClipboardEvent, place: Place) => {
    const pasted = event.clipboardData.getData("text/plain");
    if (!/[\t\n]/.test(pasted.trim())) return;
    event.preventDefault();
    const cells = cellsParse(pasted).slice(0, MOST_ROWS + 1);
    const blank = rows.every((row) => row.every((cell) => cell === ""));
    // Into an empty table goes a whole one, with the names of its columns.
    const after = blank && place.row === 0 && place.at === 0 ? tableRead(cells) : filled(table, place, cells);
    onChange({ ...after, rows: after.rows.slice(0, MOST_ROWS) });
    show(null);
  };
  const rename = (at: number, name: string) => {
    if (!name || columns.some((column, index) => index !== at && column.name === name)) return;
    onChange({ ...table, columns: columns.map((column, index) => (index === at ? { ...column, name } : column)) });
  };
  const type = (at: number, value: string) =>
    onChange({
      ...table,
      columns: columns.map((column, index) => (index === at ? { ...column, type: value as CellType } : column)),
    });
  const without = <T,>(items: T[], at: number) => items.filter((_, index) => index !== at);
  return (
    <div className={cn("flex min-h-0 flex-col gap-2", className)}>
      <div className="min-h-0 overflow-auto rounded-lg border bg-secondary-background">
        <table className="w-full border-separate border-spacing-0 text-left">
          <thead className="sticky top-0 z-10 bg-secondary">
            <tr>
              <th className="w-10 min-w-10 border-r border-b" aria-label={t`Row`} />
              {columns.map((column, at) => (
                <th
                  key={at}
                  className="group/column min-w-36 border-r border-b p-1 align-top font-normal last:border-r-0"
                >
                  <div className="flex items-center gap-1">
                    <TextInput
                      value={column.name}
                      onCommit={(name) => rename(at, name.trim())}
                      aria-label={t`Name of column ${at + 1}`}
                      disabled={disabled}
                      className="h-7 min-w-0 flex-1 px-2 font-bold"
                    />
                    {!disabled && columns.length > 1 && (
                      <IconButton
                        label={t`Remove ${column.name}`}
                        type="button"
                        size="icon-xs"
                        onClick={() => {
                          show(null);
                          onChange({ columns: without(columns, at), rows: rows.map((row) => without(row, at)) });
                        }}
                      >
                        <XIcon />
                      </IconButton>
                    )}
                  </div>
                  <Choice
                    value={column.type}
                    options={[...CELL_TYPES]}
                    onChange={(value) => type(at, value)}
                    disabled={disabled}
                    className="mt-1 h-7! border-transparent bg-transparent px-2 text-xs text-muted-foreground shadow-none"
                  />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index} className="group/row">
                <td className="border-r border-b bg-secondary/50 text-center text-xs text-muted-foreground tabular-nums">
                  {disabled ? (
                    index + 1
                  ) : (
                    <button
                      type="button"
                      className="h-7 w-full"
                      aria-label={t`Remove row ${index + 1}`}
                      title={t`Remove the row`}
                      onClick={() => {
                        show(null);
                        onChange({ ...table, rows: without(rows, index) });
                      }}
                    >
                      <span className="group-hover/row:hidden">{index + 1}</span>
                      <XIcon className="mx-auto hidden size-3.5 group-hover/row:block" />
                    </button>
                  )}
                </td>
                {columns.map((column, at) => {
                  const cell = row[at] ?? "";
                  const here = active?.row === index && active.at === at;
                  return (
                    <td key={at} className="h-7 max-w-60 border-r border-b p-0 last:border-r-0">
                      {here ? (
                        <input
                          autoFocus
                          aria-label={t`${column.name}, row ${index + 1}`}
                          className="h-7 w-full bg-accent px-2 font-mono text-[0.8125rem] outline-2 -outline-offset-2 outline-main"
                          value={text}
                          onChange={(event) => setText(event.target.value)}
                          onFocus={(event) => event.target.select()}
                          onBlur={() => go(null)}
                          onKeyDown={(event) => press(event, active)}
                          onPaste={(event) => paste(event, active)}
                        />
                      ) : (
                        <button
                          type="button"
                          disabled={disabled}
                          aria-label={t`${column.name}, row ${index + 1}: ${cell || "empty"}`}
                          title={cellFits(cell, column.type) ? undefined : t`This is no ${column.type}`}
                          className={cn(
                            "block h-7 w-full cursor-text truncate px-2 text-left font-mono text-[0.8125rem] hover:bg-accent",
                            ["Int64", "Float64"].includes(column.type) && "text-right",
                            !cellFits(cell, column.type) && "bg-destructive/30 text-destructive-ink",
                          )}
                          // Before the field that was open is left, which would draw the table anew under the pointer.
                          onMouseDown={(event) => {
                            event.preventDefault();
                            go({ row: index, at });
                          }}
                          onFocus={() => active === null && show({ row: index, at })}
                        >
                          {cell}
                        </button>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!disabled && (
        <div className="flex shrink-0 gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={rows.length >= MOST_ROWS}
            onClick={() => go({ row: rows.length, at: 0 })}
          >
            <PlusIcon /> <Trans>Row</Trans>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              const name = fresh(new Set(columns.map((column) => column.name)));
              onChange({ columns: [...columns, { name, type: "String" }], rows: rows.map((row) => [...row, ""]) });
            }}
          >
            <PlusIcon /> <Trans>Column</Trans>
          </Button>
        </div>
      )}
    </div>
  );
}
