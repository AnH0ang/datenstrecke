/** Small tables that are typed in or pasted: text to cells, and cells to the values of a flow file. */
import type { Value } from "./graph";

export const CELL_TYPES = ["String", "Int64", "Float64", "Boolean", "Date", "Datetime"] as const;
export type CellType = (typeof CELL_TYPES)[number];
/** Every cell as the text that stands in the grid. An empty one has no value. */
export type Table = { columns: { name: string; type: CellType }[]; rows: string[][] };
/** The engine takes no more. A larger table is a file. */
export const MOST_ROWS = 1000;

const PATTERNS: [CellType, RegExp][] = [
  ["Boolean", /^(true|false)$/i],
  // A number that starts with a zero is a code, such as a postcode.
  ["Int64", /^-?(0|[1-9]\d{0,14})$/],
  ["Float64", /^-?((0|[1-9]\d*)(\.\d*)?|\.\d+)(e[-+]?\d+)?$/i],
  ["Date", /^\d{4}-\d{2}-\d{2}$/],
  ["Datetime", /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/],
];

/** The narrowest type that every value of a column has. */
export function typeGuess(values: string[]): CellType {
  const given = values.filter((value) => value !== "");
  if (!given.length) return "String";
  return PATTERNS.find(([, pattern]) => given.every((value) => pattern.test(value)))?.[0] ?? "String";
}

/** Whether a cell can be read as its type. An empty one always can. */
export const cellFits = (text: string, type: CellType) =>
  text === "" ||
  type === "String" ||
  PATTERNS.some(([name, pattern]) => (name === type || (type === "Float64" && name === "Int64")) && pattern.test(text));

/** Text from a spreadsheet, or a CSV file, as cells. Quotes hold a separator or a line break. */
export function cellsParse(text: string): string[][] {
  const first = text.split(/\r?\n/, 1)[0] ?? "";
  const separator = ["\t", ";", ","].find((sign) => first.includes(sign)) ?? "\t";
  const rows: string[][] = [[""]];
  let quoted = false;
  const put = (sign: string) => {
    const row = rows.at(-1)!;
    row[row.length - 1] += sign;
  };
  for (let at = 0; at < text.length; at += 1) {
    const sign = text[at]!;
    if (quoted && sign === '"' && text[at + 1] === '"') put(text[++at]!);
    else if (quoted && sign === '"') quoted = false;
    else if (quoted) put(sign);
    else if (sign === '"' && rows.at(-1)!.at(-1) === "") quoted = true;
    else if (sign === separator) rows.at(-1)!.push("");
    else if (sign === "\n") rows.push([""]);
    else if (sign !== "\r") put(sign);
  }
  return rows.map((row) => row.map((cell) => cell.trim())).filter((row) => row.some(Boolean));
}

/** Whether a text is a table and not a sentence: at least two rows with the same number of cells, and two of them. */
export function isTable(text: string): boolean {
  const cells = cellsParse(text);
  const width = cells[0]?.length ?? 0;
  return cells.length > 1 && width > 1 && cells.every((row) => row.length === width);
}

/** Cells as a table. The first row names the columns when it reads like names: all there, all different, no numbers. */
export function tableRead(cells: string[][]): Table {
  const width = Math.max(1, ...cells.map((row) => row.length));
  const first = cells[0] ?? [];
  const named =
    first.length === width &&
    new Set(first).size === width &&
    first.every((cell) => cell !== "" && typeGuess([cell]) === "String");
  const rows = (named ? cells.slice(1) : cells).map((row) => Array.from({ length: width }, (_, at) => row[at] ?? ""));
  return {
    columns: Array.from({ length: width }, (_, at) => ({
      name: named ? first[at]! : `column_${at + 1}`,
      type: typeGuess(rows.map((row) => row[at]!)),
    })),
    rows,
  };
}

/** What a cell is in the file. Text that does not fit its type stays as it is, so that the check can name it. */
function cellWrite(text: string, type: CellType): string | number | boolean | null {
  if (text === "") return null;
  if (!cellFits(text, type)) return text;
  if (type === "Boolean") return text.toLowerCase() === "true";
  return type === "Int64" || type === "Float64" ? Number(text) : text;
}

/** The field `values` of a dataset. */
export const tableWrite = ({ columns, rows }: Table): Value => ({
  types: Object.fromEntries(columns.map(({ name, type }) => [name, type])),
  rows: rows.map((row) => row.map((cell, at) => cellWrite(cell, columns[at]!.type))),
});

/** The other way round, from what stands in the file. */
export function tableOf(value: unknown): Table {
  const { types, rows } = (typeof value === "object" && value !== null ? value : {}) as Value;
  const columns = Object.entries((types ?? {}) as Record<string, string>).map(([name, type]) => ({
    name,
    type: CELL_TYPES.find((item) => item === type) ?? "String",
  }));
  const shown = (cell: unknown) =>
    typeof cell === "string" ? cell : typeof cell === "number" || typeof cell === "boolean" ? String(cell) : "";
  return {
    columns,
    rows: (Array.isArray(rows) ? rows : []).map((row: unknown) =>
      columns.map((_, at) => shown(Array.isArray(row) ? row[at] : null)),
    ),
  };
}
