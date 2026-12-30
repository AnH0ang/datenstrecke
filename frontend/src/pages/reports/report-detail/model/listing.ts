/** What a table of a report shows: its numbers in words, its totals and the colors of its cells. */

import { t } from "@lingui/core/macro";

import { columnKind } from "@/entities/dataset";
import { type CellColor, type Color, listingRead, type ReportItem, type Total } from "@/entities/report";
import { type Cell, nestedText } from "@/shared/lib/arrow";
import { count, figure, listed, percent as percented, rows as rowsOf } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";

import type { Answer } from "./use-report";

export type TableAnswer = NonNullable<Answer["table"]>;
export type Column = TableAnswer["columns"][number];
type TotalAnswer = TableAnswer["totals"][number];

export const isNumeric = (column: { type: string }) => columnKind(column.type) === "number";

/** A share, also one of more than the whole or below 0, which numbers of both signs have. */
const percent = (part: number) =>
  part === 0 || Math.abs(part) >= 0.001
    ? percented(part, 1)
    : part > 0
      ? `< ${percented(0.001, 1)}`
      : `> ${percented(-0.001, 1)}`;

/** The number in a cell, as a share where the column shows shares. A decimal comes as a text. */
export function numberOf(cell: unknown, whole: number | null = null): number | null {
  if (cell === null || cell === "" || typeof cell === "object") return null;
  const value = Number(cell);
  if (!Number.isFinite(value)) return null;
  // Nothing can be a share of 0.
  return whole === null ? value : whole === 0 ? null : value / whole;
}

export function cellText(cell: unknown, column: Column): string {
  if (cell === null) return "–";
  if (column.whole !== null) {
    const part = numberOf(cell, column.whole);
    return part === null ? "–" : percent(part);
  }
  if (typeof cell === "number") return figure(cell);
  return typeof cell === "object"
    ? nestedText(cell as Cell | object)
    : textOf(cell).replace(/^(\d{4}-\d\d-\d\d)T/, "$1 ");
}

const WORDS: Record<string, (value: string) => string> = {
  mean: (value) => t`mean ${value}`,
  median: (value) => t`median ${value}`,
  min: (value) => t`min ${value}`,
  max: (value) => t`max ${value}`,
};
/** A number of rows is no part of the values. */
const NUMBERS: Record<string, (value: string) => string> = {
  count: (value) => t`${value} rows`,
  distinct: (value) => t`${value} different`,
};

/** A total in words. What is no sum says so, because it stands where people expect one. */
export function totalText({ measure, value }: TotalAnswer, column: Column): string {
  if (value === null) return "–";
  const counted = NUMBERS[measure];
  if (counted) return counted(figure(value));
  const text = cellText(value, column);
  return WORDS[measure]?.(text) ?? text;
}

/** Where the word for a row of totals stands: below the first column that has none. */
export const labelAt = (columns: Column[], totals: TotalAnswer[]) =>
  columns.findIndex((column) => !totals.some((total) => total.column === column.name));

/**
 * The answer with only what the item still asks for, because an answer stays while the report is edited. `missing`
 * tells whether something was added since that only the server can work out.
 */
export function answerFit(item: ReportItem, answer: TableAnswer): { table: TableAnswer; missing: boolean } {
  const { shares, totals, subtotals } = listingRead(item);
  const asked = (total: Total | TotalAnswer) => (other: Total | TotalAnswer) =>
    other.column === total.column && other.measure === total.measure;
  const kept = (found: TotalAnswer[]) => found.filter((total) => totals.some(asked(total)));
  const table = {
    ...answer,
    columns: answer.columns.map((column) => (shares.includes(column.name) ? column : { ...column, whole: null })),
    totals: kept(answer.totals),
    subtotals: answer.subtotals
      .filter((group) => group.column === subtotals)
      .map((group) => ({ ...group, totals: kept(group.totals) })),
  };
  const missing =
    totals.some((total) => !table.totals.some(asked(total))) ||
    (Boolean(subtotals) && totals.length > 0 && answer.rows.length > 0 && !table.subtotals.length) ||
    // A column in which every value is missing has no total either.
    shares.some((name) => {
      const at = table.columns.findIndex((column) => column.name === name);
      return table.columns[at]?.whole === null && answer.rows.some((row) => numberOf(row[at]) !== null);
    });
  return { table, missing };
}

/** How many rows there are, and that the numbers below the table are about all of them. */
export function tableNote({ rows, total, totals, columns }: TableAnswer): string {
  if (rows.length >= total) return rowsOf(total);
  const names = [
    ...(totals.length ? [t`totals`] : []),
    ...(columns.some((column) => column.whole !== null) ? [t`shares`] : []),
  ];
  const part = t`${count(rows.length)} of ${count(total)} rows`;
  return names.length ? `${part} · ${t`${listed(names)} count all of them`}` : part;
}

/** The color of a cell: a rule that fits it, or its place between the lowest and the highest number as `part`. */
export type Paint = { color: Color; part?: number };

/** What colors the cells of a column. The numbers are the ones that the column shows, so shares where it shows them. */
export function painter(
  colors: CellColor[],
  column: Column,
  cells: unknown[],
): ((cell: unknown) => Paint | null) | null {
  const own = colors.filter((color) => color.column === column.name);
  if (!own.length) return null;
  const numbers = cells.flatMap((cell) => numberOf(cell, column.whole) ?? []);
  const [low, high] = [Math.min(...numbers), Math.max(...numbers)];
  return (cell) => {
    const rule = own.find((color) => color.op && fits(color, cell, column));
    if (rule) return { color: rule.color };
    const scale = own.find((color) => !color.op);
    const value = isNumeric(column) ? numberOf(cell, column.whole) : null;
    return scale && value !== null ? { color: scale.color, part: high > low ? (value - low) / (high - low) : 1 } : null;
  };
}

/** The same comparison as in a filter: what is missing is not equal to anything. */
function fits({ op, value = "" }: CellColor, cell: unknown, column: Column): boolean {
  if (cell === null) return op === "ne";
  const kind = columnKind(column.type);
  const [left, right] =
    kind === "number"
      ? [numberOf(cell, column.whole), Number(value)]
      : kind === "time"
        ? [timeOf(cell), timeOf(value)]
        : [textOf(cell), kind === "boolean" ? String(value).toLowerCase() : String(value)];
  if (left === null) return false;
  switch (op) {
    case "lt":
      return left < right;
    case "le":
      return left <= right;
    case "gt":
      return left > right;
    case "ge":
      return left >= right;
    case "eq":
      return left === right;
    default:
      return left !== right;
  }
}

/** The Studio shows every time in UTC, so a rule means that too. */
function timeOf(value: unknown): number {
  const text = textOf(value);
  return Date.parse(/T.*(Z|[+-]\d\d:?\d\d)$/.test(text) || text.length <= 10 ? text : `${text.replace(" ", "T")}Z`);
}
