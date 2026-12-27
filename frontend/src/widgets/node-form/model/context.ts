import { useCheck } from "@/entities/flow";

export type ColumnInfo = { name: string; type: string };

/** The columns of a dataset, as far as the check could derive them. */
export function useColumnsOf() {
  const { data } = useCheck();
  return (name: unknown): ColumnInfo[] =>
    typeof name === "string"
      ? Object.entries(data?.schemas[name] ?? {}).map(([column, type]) => ({ name: column, type }))
      : [];
}

/** The columns of several datasets, each name once. */
export const columnsJoin = (all: ColumnInfo[][]): ColumnInfo[] => [
  ...new Map(all.flat().map((column) => [column.name, column])).values(),
];

export const isNumber = (type: string) => /^(U?Int|Float|Decimal)/.test(type);
export const isTime = (type: string) => /^(Date|Datetime|Time)/.test(type);
/** Whether values of two types can be compared. A type that is not known fits any other. */
export const isLike = (one: string, other: string) =>
  !one || !other || one === other || (isNumber(one) && isNumber(other)) || (isTime(one) && isTime(other));
