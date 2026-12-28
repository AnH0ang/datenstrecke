import type { Cell, Grid } from "@/shared/lib/arrow";

const OLD = "__before";
const DIFFERS = "__differs";

/** A value, and the one before it where they are not the same. */
export type Pair = { now: Cell; was?: Cell };
export type Differences = { columns: { name: string; type: string; numeric: boolean }[]; rows: Pair[][] };

/**
 * Puts the old values of changed rows into the cells of the new ones. Which cells are different is said by the
 * server, because a small difference between two numbers may count as none.
 */
export function differencesRead(grid: Grid): Differences {
  const at = new Map(grid.columns.map((column, index) => [column.name, index]));
  const differs = at.get(DIFFERS);
  if (differs === undefined)
    return { columns: grid.columns, rows: grid.rows.map((row) => row.map((now) => ({ now }))) };
  const columns = grid.columns.filter(
    ({ name }) => name !== DIFFERS && !(name.endsWith(OLD) && at.has(name.slice(0, -OLD.length))),
  );
  return {
    columns,
    rows: grid.rows.map((row) => {
      // A list arrives as one text. This also finds a name with a comma in it.
      const names = `, ${String(row[differs])}, `;
      return columns.map(({ name }) => {
        const now = row[at.get(name)!] ?? null;
        return names.includes(`, ${name}, `) ? { now, was: row[at.get(name + OLD)!] ?? null } : { now };
      });
    }),
  };
}
