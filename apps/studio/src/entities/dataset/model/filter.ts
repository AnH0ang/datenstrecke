import { t } from "@lingui/core/macro";

import type { FilterOp } from "@/shared/api";

import { columnKind } from "./column";

/** Keeps the rows for which it is true. */
export type Filter = { column: string; op: FilterOp; value: string };

export const OPS: Record<FilterOp, string> = {
  eq: t`is`,
  ne: t`is not`,
  lt: t`less than`,
  le: t`at most`,
  gt: t`more than`,
  ge: t`at least`,
  contains: t`contains`,
  starts_with: t`starts with`,
  null: t`is null`,
  not_null: t`is not null`,
};
const NULLS: FilterOp[] = ["null", "not_null"];
const ORDER: FilterOp[] = ["gt", "ge", "lt", "le"];

/** The comparisons that fit the type of a column. The first one is what a new filter starts with. */
export function opsOf(type: string): FilterOp[] {
  switch (columnKind(type)) {
    case "number":
      return ["eq", "ne", ...ORDER, ...NULLS];
    case "time":
      return ["ge", "lt", "gt", "le", "eq", "ne", ...NULLS];
    case "boolean":
      return ["eq", ...NULLS];
    case "nested":
      return NULLS;
    default:
      return ["eq", "ne", "contains", "starts_with", ...NULLS];
  }
}

/** Whether a filter says enough to be used. Text can also be compared with nothing at all. */
export const filterReady = ({ column, op, value }: Filter, type: string) =>
  column !== "" && (NULLS.includes(op) || value !== "" || columnKind(type) === "text");

/** Filters as they come from an address, which anybody can write. */
export function filtersRead(value: unknown): Filter[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item: Partial<Filter> | null) =>
    typeof item?.column === "string" && item.op !== undefined && item.op in OPS
      ? [{ column: item.column, op: item.op, value: String(item.value ?? "") }]
      : [],
  );
}
