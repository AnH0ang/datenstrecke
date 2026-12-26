import { useCheck } from "@/entities/flow";

export type ColumnInfo = { name: string; type: string };

/** The columns behind a reference such as `split.train`, as the check derived them. */
export function useColumnsOf() {
  const { data } = useCheck();
  return (reference: unknown): ColumnInfo[] => {
    if (typeof reference !== "string") return [];
    const [name = "", output = ""] = reference.split(".");
    return Object.entries(data?.schemas[name]?.[output] ?? {}).map(([column, type]) => ({ name: column, type }));
  };
}

export const isNumber = (type: string) => /^(U?Int|Float|Decimal)/.test(type);
export const isTime = (type: string) => /^(Date|Datetime|Time)/.test(type);
