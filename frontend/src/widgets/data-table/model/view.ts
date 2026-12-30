/** How the rows of a preview are looked at. It changes nothing in the data and nothing in the steps. */
import { language } from "@/shared/i18n";
import type { Cell, Grid } from "@/shared/lib/arrow";

export type View = {
  hidden: string[];
  /** Columns in the order that somebody gave them. One that is not named comes after them. */
  order: string[];
  /** Only rows that hold this text are shown. */
  text: string;
};

export const PLAIN: View = { hidden: [], order: [], text: "" };

const number = new Intl.NumberFormat(language, { maximumFractionDigits: 6 });

/** A value the way the table shows it. */
export const cellText = (value: Cell): string =>
  value === null ? "null" : typeof value === "number" ? number.format(value) : String(value);

/** All columns in the order of the view, also the hidden ones. */
export function columnsOrder(names: string[], order: string[]): string[] {
  const known = order.filter((name) => names.includes(name));
  return [...known, ...names.filter((name) => !known.includes(name))];
}

/** The part of the rows that the view shows. */
export function gridView(grid: Grid, view: View): Grid {
  const names = grid.columns.map((column) => column.name);
  const places = columnsOrder(names, view.order)
    .filter((name) => !view.hidden.includes(name))
    .map((name) => names.indexOf(name));
  const typed = view.text.trim().toLowerCase();
  const holds = (value: Cell | undefined) =>
    value !== undefined &&
    // A number is found with and without its separators.
    (cellText(value).toLowerCase().includes(typed) || String(value).toLowerCase().includes(typed));
  const rows = typed ? grid.rows.filter((row) => places.some((place) => holds(row[place]))) : grid.rows;
  if (places.length === names.length && places.every((place, index) => place === index)) return { ...grid, rows };
  return {
    columns: places.flatMap((place) => grid.columns[place] ?? []),
    rows: rows.map((row) => places.map((place) => row[place] ?? null)),
  };
}
