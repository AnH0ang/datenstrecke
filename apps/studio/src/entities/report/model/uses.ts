/** What in a report counts on a column. */

import { t } from "@lingui/core/macro";

import { type Place, sqlNames, sqlRename, sqlTables } from "@/entities/flow/@x/report";

import type { ReportItem } from "./report";
import { listingColumns } from "./table";

/** The settings of a chart that name a column. */
const COLUMNS = ["x", "row", "y", "color"];
/** A name that no column has, so that every place where the column is meant shows. */
const MARK = "\u0001";

/**
 * The items of a report that use a column of a dataset, each by its title. Without a column, the ones that show the
 * dataset at all.
 */
export const itemsUsing = (items: ReportItem[], dataset: string, column: string): Place[] =>
  items.flatMap((item, index) =>
    (item.query ? queryUses(item.query, dataset, column) : itemUses(item, dataset, column))
      ? [{ label: item.title || t`Item ${index + 1}`, text: column || dataset }]
      : [],
  );

function itemUses(item: ReportItem, dataset: string, column: string): boolean {
  if (item.dataset !== dataset) return false;
  const filters = Array.isArray(item.filters) ? (item.filters as { column?: unknown }[]) : [];
  return (
    !column ||
    COLUMNS.some((name) => item[name] === column) ||
    filters.some((filter) => filter.column === column) ||
    listingColumns(item).includes(column)
  );
}

function queryUses(query: string, dataset: string, column: string): boolean {
  if (!sqlNames(query).has(dataset)) return false;
  const tables = sqlTables(query, dataset);
  const owner = (table: string) => !table || tables.has(table);
  return !column || sqlRename(query, new Map([[column, column + MARK]]), { aliases: false, owner }) !== query;
}
