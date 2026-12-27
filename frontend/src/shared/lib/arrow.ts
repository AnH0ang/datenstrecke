import { type Table, tableFromIPC } from "apache-arrow";

import { textOf } from "./text";

export type Cell = string | number | boolean | null;
export type Grid = { columns: { name: string; type: string; numeric: boolean }[]; rows: Cell[][] };

function shown(value: unknown, type: string): Cell {
  if (value === null || value === undefined) return null;
  if (typeof value === "bigint") return Number(value);
  if (type.startsWith("Timestamp"))
    return new Date(Number(value))
      .toISOString()
      .replace("T", " ")
      .replace(/\.000Z$|Z$/, "");
  if (type.startsWith("Date")) return new Date(Number(value)).toISOString().slice(0, 10);
  if (typeof value === "number" || typeof value === "boolean" || typeof value === "string") return value;
  return nestedText(JSON.parse(JSON.stringify(value, plain)));
}

const plain = (_: string, inner: unknown) => (typeof inner === "bigint" ? Number(inner) : inner);

/** A list or a struct in one line: `spend 5 0.31, plan pro -0.02` for the reasons of a prediction. */
export function nestedText(value: unknown): string {
  if (Array.isArray(value)) return value.map(nestedText).join(", ");
  if (typeof value === "object" && value !== null) return Object.values(value).map(nestedText).join(" ");
  if (typeof value === "number" && !Number.isInteger(value)) return String(Number(value.toPrecision(3)));
  return value === null || value === undefined ? "null" : textOf(value);
}

/** Arrow types, written the way Polars writes them. */
function typeName(type: string): string {
  if (type.startsWith("Timestamp")) return "Datetime";
  if (type.startsWith("Date")) return "Date";
  if (type === "Bool") return "Boolean";
  if (/^(List|FixedSizeList|LargeList)/.test(type)) return "List";
  if (type.startsWith("Struct")) return "Struct";
  if (/Utf8|Dictionary/.test(type)) return "String";
  return type.replace("Uint", "UInt");
}

export async function gridRead(data: Blob | ArrayBuffer): Promise<Grid> {
  const table: Table = tableFromIPC(data instanceof Blob ? await data.arrayBuffer() : data);
  const fields = table.schema.fields.map((field) => ({ name: field.name, type: String(field.type) }));
  const vectors = fields.map((_, index) => table.getChildAt(index));
  return {
    columns: fields.map(({ name, type }) => ({
      name,
      type: typeName(type),
      numeric: /^(Int|Uint|Float|Decimal)/.test(type),
    })),
    rows: Array.from({ length: table.numRows }, (_, row) =>
      vectors.map((vector, index) => shown(vector?.get(row), fields[index]?.type ?? "")),
    ),
  };
}

/** An answer of the API that is a stream of rows, with what its header says about them. */
export async function rowsRead<T>({ data, response }: { data: unknown; response: Response }) {
  return { grid: await gridRead(data as Blob), about: JSON.parse(response.headers.get("X-Preview") ?? "{}") as T };
}
