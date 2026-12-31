/** Which cells of a table are selected, and what they are on the clipboard. */
import type { Cell, Grid } from "@/shared/lib/arrow";

export type Place = [row: number, column: number];
/** From the cell where the selection began to the one that the next arrow key moves on from. */
export type Range = { from: Place; to: Place };
export type Box = { top: number; bottom: number; left: number; right: number };

export const boxOf = ({ from, to }: Range): Box => ({
  top: Math.min(from[0], to[0]),
  bottom: Math.max(from[0], to[0]),
  left: Math.min(from[1], to[1]),
  right: Math.max(from[1], to[1]),
});

export const boxSize = (box: Box) => ({ rows: box.bottom - box.top + 1, columns: box.right - box.left + 1 });

/** Whole rows, from the one where a selection began to where it is now. */
export const rowsRange = ({ from, to }: Range, columns: number): Range => ({
  from: [from[0], 0],
  to: [to[0], columns - 1],
});

/** Without quotes, a line break in a text would start a new row. */
const quoted = (text: string) => (/[\t\r\n]|^"/.test(text) ? `"${text.replaceAll('"', '""')}"` : text);

/**
 * The selected cells as spreadsheets take them: a tab between two cells, and a line for each row. Values are written
 * in full, without the separators that a table shows in a large number, and null is an empty cell.
 */
export function cellsCopy(columns: Grid["columns"], rows: Cell[][], box: Box, header = false): string {
  const part = <T>(row: T[]) => row.slice(box.left, box.right + 1);
  const values = rows.slice(box.top, box.bottom + 1).map((row) => part(row).map((value) => String(value ?? "")));
  const lines = header ? [part(columns).map((column) => column.name), ...values] : values;
  const { rows: height, columns: width } = boxSize(box);
  // A single value is itself, to be put into any other text.
  if (height * width === 1 && !header) return lines[0]?.[0] ?? "";
  return lines.map((line) => line.map(quoted).join("\t")).join("\n");
}
