import type { Cell } from "@/shared/lib/arrow";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

/** A few rows, each cell as it is and none left out. */
export const CellTable = ({ columns, rows }: { columns: { name: string; numeric?: boolean }[]; rows: Cell[][] }) => (
  <div className="max-h-64 overflow-auto rounded-md border bg-secondary-background">
    <Table className="text-xs">
      <TableHeader>
        <TableRow>
          {columns.map(({ name, numeric }) => (
            <TableHead key={name} className={`h-7 px-2 font-mono text-xs ${numeric ? "text-right" : ""}`}>
              {name}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row, index) => (
          <TableRow key={index}>
            {row.map((cell, place) => (
              <TableCell
                key={place}
                className={`px-2 py-1 font-mono ${columns[place]?.numeric ? "text-right tabular-nums" : ""}`}
              >
                {cell === null ? <span className="text-muted-foreground italic">null</span> : String(cell) || '""'}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  </div>
);
