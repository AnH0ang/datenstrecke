/** Steps that start from a column or from one of its values. */

import { t } from "@lingui/core/macro";

import { sqlName, type Value } from "@/entities/flow";

export type Start = { title: string; op: Value };

const sqlText = (value: string) => `'${value.replaceAll("'", "''")}'`;

const isNumber = (type: string) => /^(U?Int|Float)/.test(type);
/** Times are shown in UTC, so one in another zone cannot be written the way it is shown. */
const isMoment = (type: string) => type.startsWith("Datetime") && !/time_zone='(?!UTC')/.test(type);

/** The steps that fit the type of a column. */
export function columnSteps(column: string, type: string): Start[] {
  const number = /^(U?Int|Float|Decimal)/.test(type);
  const name = sqlName(column);
  return [
    { title: t`Filter rows`, op: { filter: number ? `${name} > 0` : type === "Boolean" ? name : `${name} = ''` } },
    ...(type === "String"
      ? [
          { title: t`Clean the text`, op: { clean_text: { columns: [column], trim: true } } },
          { title: t`Find and replace`, op: { replace: { columns: [column], find: "" } } },
          { title: t`Extract with a pattern`, op: { extract: { column, pattern: "", into: [`${column}_1`] } } },
          { title: t`Parse dates`, op: { parse_dates: { columns: [column], formats: [] } } },
          { title: t`Map its values`, op: { map_values: { column, to: {} } } },
        ]
      : []),
    ...(number
      ? [
          { title: t`Round`, op: { round: { columns: [column], decimals: 1 } } },
          { title: t`Sort into bins`, op: { bin: { column, quantiles: 4, into: `${column}_bin` } } },
          { title: t`Outliers`, op: { outliers: { columns: [column] } } },
        ]
      : []),
    ...(type.startsWith("Date")
      ? [
          { title: t`Take its parts`, op: { date_parts: { column, parts: ["year", "month"] } } },
          {
            title: t`Move it`,
            op: { date_shift: { column, by: 1, unit: "working_day", into: `${column}_moved` } },
          },
        ]
      : []),
    ...(type.startsWith("List")
      ? [{ title: t`Take from the lists`, op: { from_list: { column, take: "length", into: `${column}_length` } } }]
      : []),
    { title: t`Compute from it`, op: { with_columns: { [`${column}_new`]: name } } },
    { title: t`Rename`, op: { rename: { [column]: `${column}_new` } } },
    { title: t`Change the type`, op: { cast: { [column]: number ? "String" : "Int64" } } },
    { title: t`Fill nulls`, op: { fill_null: { columns: [column], value: number ? 0 : "unknown" } } },
    { title: t`Sort descending`, op: { sort: [`${column} DESC NULLS LAST`] } },
    { title: t`Group by it`, op: { group_by: { by: [column], agg: { rows: "COUNT(*)" } } } },
    { title: t`Drop`, op: { drop: [column] } },
  ];
}

/** The steps that a value of a column suggests. A list or a mapping has none, because no expression can name it. */
export function valueSteps(column: string, type: string, value: string | number | boolean | null): Start[] {
  const name = sqlName(column);
  if (value === null)
    return [
      { title: t`Remove rows with null`, op: { drop_nulls: [column] } },
      { title: t`Keep only rows with null`, op: { filter: `${name} IS NULL` } },
      ...(isNumber(type) || type === "Boolean" || type === "String"
        ? [
            {
              title: t`Fill nulls`,
              op: {
                fill_null: { columns: [column], value: isNumber(type) ? 0 : type === "String" ? "unknown" : false },
              },
            },
          ]
        : []),
    ];
  if (typeof value === "boolean")
    return [
      { title: t`Keep rows with ${String(value)}`, op: { filter: value ? name : `NOT ${name}` } },
      { title: t`Remove rows with ${String(value)}`, op: { filter: `${name} IS NOT ${value ? "TRUE" : "FALSE"}` } },
    ];
  if (typeof value === "string" && isMoment(type)) {
    const day = `DATE ${sqlText(value.slice(0, 10))}`;
    return [
      { title: t`Keep rows of this day`, op: { filter: `CAST(${name} AS DATE) = ${day}` } },
      { title: t`Remove rows of this day`, op: { filter: `CAST(${name} AS DATE) IS DISTINCT FROM ${day}` } },
      { title: t`Keep rows from this day on`, op: { filter: `CAST(${name} AS DATE) >= ${day}` } },
      { title: t`Keep rows up to this day`, op: { filter: `CAST(${name} AS DATE) <= ${day}` } },
    ];
  }
  // A whole number beyond this size was rounded on its way to the screen.
  const exact = typeof value === "number" && isNumber(type) && (!type.includes("Int") || Number.isSafeInteger(value));
  const ordered = exact || (typeof value === "string" && type === "Date");
  if (!ordered && !(typeof value === "string" && /^(String|Categorical|Enum)/.test(type))) return [];
  const written = typeof value === "number" ? String(value) : `${ordered ? "DATE " : ""}${sqlText(value)}`;
  const other = typeof value === "number" ? "0" : ordered ? "NULL" : "'new value'";
  return [
    { title: t`Keep rows with this value`, op: { filter: `${name} = ${written}` } },
    { title: t`Remove rows with this value`, op: { filter: `${name} IS DISTINCT FROM ${written}` } },
    ...(ordered
      ? [
          { title: t`Keep rows from this value up`, op: { filter: `${name} >= ${written}` } },
          { title: t`Keep rows up to this value`, op: { filter: `${name} <= ${written}` } },
        ]
      : []),
    { title: t`Turn this value into null`, op: { with_columns: { [column]: `NULLIF(${name}, ${written})` } } },
    {
      title: t`Replace this value`,
      op: { with_columns: { [column]: `CASE WHEN ${name} = ${written} THEN ${other} ELSE ${name} END` } },
    },
  ];
}
