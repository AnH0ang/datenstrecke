import { useCheck } from "@/entities/flow";

export type ColumnInfo = { name: string; type: string };

/** The columns behind a reference such as `split.train`, as the check derived them. */
/** The columns of a data node, as far as the check could derive them. */
export function useColumnsOf() {
  const { data } = useCheck();
  return (name: unknown): ColumnInfo[] =>
    typeof name === "string"
      ? Object.entries(data?.schemas[name] ?? {}).map(([column, type]) => ({ name: column, type }))
      : [];
}

export const isNumber = (type: string) => /^(U?Int|Float|Decimal)/.test(type);
export const isTime = (type: string) => /^(Date|Datetime|Time)/.test(type);
