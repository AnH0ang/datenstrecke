import { cn } from "cn";
import { memo } from "react";

import type { Cell, Grid } from "@/shared/lib/arrow";
import { count } from "@/shared/lib/format";

import { cellText } from "../model/view";

export const cellId = (table: string, row: number, column: number) => `${table}-${row}-${column}`;

type Props = {
  table: string;
  index: number;
  /** What it is called, which is its place among all rows and not only among the ones of this page. */
  number: number;
  cells: Cell[];
  columns: Grid["columns"];
  height: number;
  /** The columns that are selected in this row. */
  left?: number | undefined;
  right?: number | undefined;
  /** The column of the cell that the arrow keys move on from. */
  active?: number | undefined;
  clickable: boolean;
};

/** One row. A selection that grows draws only the rows that it reaches. */
export const Row = memo(function Row(props: Props) {
  const { table, index, number, cells, columns, height, left = 0, right = -1, active, clickable } = props;
  const whole = left === 0 && right === columns.length - 1;
  return (
    <tr style={{ height }} className="hover:bg-accent">
      <th
        scope="row"
        data-row={index}
        className={cn(
          "sticky left-0 z-1 cursor-pointer border-r-1 border-b-1 border-r-border border-b-border/20 px-2 text-right font-normal text-muted-foreground tabular-nums select-none",
          whole ? "on-main" : "bg-card hover:bg-accent",
        )}
      >
        {count(number)}
      </th>
      {cells.map((value, column) => {
        const chosen = column >= left && column <= right;
        return (
          <td
            key={columns[column]?.name}
            id={cellId(table, index, column)}
            data-row={index}
            data-column={column}
            aria-selected={chosen}
            // A long text is cut off, so it can be read by pointing at it.
            title={typeof value === "string" && value.length > 30 ? value : undefined}
            className={cn(
              "max-w-72 truncate border-r-1 border-b-1 border-border/20 px-3 whitespace-nowrap last:border-r-0",
              columns[column]?.numeric && "text-right tabular-nums",
              clickable && "cursor-pointer hover:inset-ring-2 hover:inset-ring-main",
              chosen && "on-main text-foreground",
              active === column && "group-focus/rows:inset-ring-2 group-focus/rows:inset-ring-ring",
            )}
          >
            {value === null ? (
              <span className={chosen ? "text-muted-foreground" : "text-muted-foreground/60"}>null</span>
            ) : (
              cellText(value)
            )}
          </td>
        );
      })}
    </tr>
  );
});
