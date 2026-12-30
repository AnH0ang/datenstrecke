/** The numbers of a tile as a file for a spreadsheet: what the tile shows, and no more. */
import type { Answer } from "./use-report";

const cell = (value: unknown): string => {
  const text =
    value === null || value === undefined
      ? ""
      : typeof value === "object"
        ? JSON.stringify(value)
        : `${value as string}`;
  // A spreadsheet runs what starts like a formula. A negative number is none.
  const safe = /^[=+\-@\t\r]/.test(text) && !Number.isFinite(Number(text)) ? `'${text}` : text;
  return /[",\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
};

const lines = (rows: unknown[][]) => `${rows.map((row) => row.map(cell).join(",")).join("\r\n")}\r\n`;

export function csvOf({ table, chart }: Pick<Answer, "table" | "chart">): string {
  if (table) return lines([table.columns.map((column) => column.name), ...table.rows]);
  if (!chart) return "";
  const box = chart.points.some((point) => point.low !== null);
  const named = chart.series.some(Boolean);
  const head = ["place", ...(chart.row_axis ? ["row"] : []), ...(named ? ["series"] : [])];
  const values = box ? (["low", "q25", "y", "q75", "high"] as const) : (["y"] as const);
  const order = new Map(chart.places.map((place, index) => [JSON.stringify(place), index]));
  const at = (place: unknown) => order.get(JSON.stringify(place)) ?? 0;
  const points = chart.points.toSorted((a, b) => at(a.x) - at(b.x) || a.series.localeCompare(b.series));
  return lines([
    [...head, ...values.map((name) => (name === "y" ? (box ? "median" : "value") : name))],
    ...points.map((point) => [
      point.x,
      ...(chart.row_axis ? [point.row] : []),
      ...(named ? [point.series] : []),
      ...values.map((name) => point[name]),
    ]),
  ]);
}
