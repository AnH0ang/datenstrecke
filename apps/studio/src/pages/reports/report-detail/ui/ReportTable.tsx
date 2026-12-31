import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { type CSSProperties, Fragment } from "react";

import type { CellColor, Color } from "@/entities/report";
import {
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from "@datenstrecke/ui/components/table";

import {
  cellText,
  isNumeric,
  labelAt,
  numberOf,
  type Paint,
  painter,
  type TableAnswer,
  totalText,
} from "../model/listing";

/** The colors of the states, which are the same in every palette and always take dark text. */
const FILLS: Record<Color, string> = {
  blue: "var(--info)",
  green: "var(--success)",
  yellow: "var(--warning)",
  red: "var(--destructive)",
};

/** A rule fills its cell. A scale goes from the color of the card to one on which the usual text can be read. */
const styleOf = ({ color, part }: Paint): CSSProperties => ({
  backgroundColor:
    part === undefined
      ? FILLS[color]
      : `color-mix(in oklab, ${FILLS[color]} calc(6% + ${part.toFixed(3)} * var(--tint)), var(--card))`,
});

const PADDING = "py-1.5 first:pl-2 last:pr-2 print:px-1 print:whitespace-normal";
const NUMBERS = "text-right tabular-nums";

type Props = { table: TableAnswer; title: string; colors: CellColor[] };

/** The rows of a table with their colors, and below them what all rows add up to. */
export function ReportTable({ table, title, colors }: Props) {
  const { columns, rows, totals, subtotals } = table;
  if (!rows.length)
    return (
      <p className="py-10 text-center text-sm text-muted-foreground">
        <Trans>No rows</Trans>
      </p>
    );
  const painters = columns.map((column, at) =>
    painter(
      colors,
      column,
      rows.map((row) => row[at]),
    ),
  );
  const sums = (found: TableAnswer["totals"], label: string, at: number) =>
    columns.map((column, index) => {
      const total = found.find((item) => item.column === column.name);
      if (index === at)
        return (
          <TableHead key={column.name} scope="row" className={cn(PADDING, "h-auto", isNumeric(column) && NUMBERS)}>
            {label}
          </TableHead>
        );
      return (
        <TableCell key={column.name} className={cn(PADDING, NUMBERS)}>
          {total && totalText(total, column)}
        </TableCell>
      );
    });
  return (
    <Table aria-label={title} className="[--tint:74%] dark:[--tint:24%] print:text-xs">
      <TableHeader>
        <TableRow>
          {columns.map((column) => (
            <TableHead
              key={column.name}
              className={cn("h-9 first:pl-2 last:pr-2 print:px-1", isNumeric(column) && "text-right")}
            >
              {column.name}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row, index) => (
          <Fragment key={index}>
            <TableRow>
              {columns.map((column, at) => {
                const paint = painters[at]?.(row[at]);
                const share = column.whole !== null && numberOf(row[at]) !== null;
                return (
                  <TableCell
                    key={column.name}
                    className={cn(
                      PADDING,
                      isNumeric(column) && NUMBERS,
                      paint && "print:[print-color-adjust:exact]",
                      paint && paint.part === undefined && "text-ink",
                    )}
                    {...(paint ? { style: styleOf(paint) } : {})}
                    {...(share ? { title: cellText(row[at], { ...column, whole: null }) } : {})}
                  >
                    {cellText(row[at], column)}
                  </TableCell>
                );
              })}
            </TableRow>
            {subtotals
              .filter((group) => group.after === index + 1)
              .map((group) => {
                const at = columns.findIndex((column) => column.name === group.column);
                const value = columns[at] ? cellText(row[at], columns[at]) : "";
                return (
                  <TableRow key={group.after} className="bg-muted font-semibold">
                    {sums(group.totals, t`Total of ${value}`, at)}
                  </TableRow>
                );
              })}
          </Fragment>
        ))}
      </TableBody>
      {totals.length > 0 && (
        <TableFooter className="bg-secondary">
          <TableRow aria-label={t`Total`}>{sums(totals, t`Total`, labelAt(columns, totals))}</TableRow>
        </TableFooter>
      )}
    </Table>
  );
}
