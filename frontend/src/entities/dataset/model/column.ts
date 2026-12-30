export type ColumnKind = "number" | "time" | "boolean" | "text" | "nested";

/** What can be done with a column, by its Polars type. */
/** `Datetime` for `Datetime(time_unit='us', time_zone=None)`. The rest belongs into a title. */
export const typeShort = (type: string) => type.split("(")[0] ?? type;

export function columnKind(type: string): ColumnKind {
  if (/^(U?Int|Float|Decimal)/.test(type)) return "number";
  if (type.startsWith("Date")) return "time";
  if (type === "Boolean") return "boolean";
  return /^(List|Array|Struct|Object|Binary)/.test(type) ? "nested" : "text";
}
