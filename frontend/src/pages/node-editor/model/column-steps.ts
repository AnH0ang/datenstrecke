/** Steps that start from a column or from one of its values. */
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
    { title: "Filter rows", op: { filter: number ? `${name} > 0` : type === "Boolean" ? name : `${name} = ''` } },
    ...(type === "String"
      ? [
          { title: "Clean the text", op: { clean_text: { columns: [column], trim: true } } },
          { title: "Find and replace", op: { replace: { columns: [column], find: "" } } },
          { title: "Extract with a pattern", op: { extract: { column, pattern: "", into: [`${column}_1`] } } },
          { title: "Parse dates", op: { parse_dates: { columns: [column], formats: [] } } },
          { title: "Map its values", op: { map_values: { column, to: {} } } },
        ]
      : []),
    ...(number
      ? [
          { title: "Round", op: { round: { columns: [column], decimals: 1 } } },
          { title: "Sort into bins", op: { bin: { column, quantiles: 4, into: `${column}_bin` } } },
          { title: "Outliers", op: { outliers: { columns: [column] } } },
        ]
      : []),
    ...(type.startsWith("Date")
      ? [
          { title: "Take its parts", op: { date_parts: { column, parts: ["year", "month"] } } },
          {
            title: "Move it",
            op: { date_shift: { column, by: 1, unit: "working_day", into: `${column}_moved` } },
          },
        ]
      : []),
    ...(type.startsWith("List")
      ? [{ title: "Take from the lists", op: { from_list: { column, take: "length", into: `${column}_length` } } }]
      : []),
    { title: "Compute from it", op: { with_columns: { [`${column}_new`]: name } } },
    { title: "Rename", op: { rename: { [column]: `${column}_new` } } },
    { title: "Change the type", op: { cast: { [column]: number ? "String" : "Int64" } } },
    { title: "Fill nulls", op: { fill_null: { columns: [column], value: number ? 0 : "unknown" } } },
    { title: "Sort descending", op: { sort: [`${column} DESC NULLS LAST`] } },
    { title: "Group by it", op: { group_by: { by: [column], agg: { rows: "COUNT(*)" } } } },
    { title: "Drop", op: { drop: [column] } },
  ];
}

/** The steps that a value of a column suggests. A list or a mapping has none, because no expression can name it. */
export function valueSteps(column: string, type: string, value: string | number | boolean | null): Start[] {
  const name = sqlName(column);
  if (value === null)
    return [
      { title: "Remove rows with null", op: { drop_nulls: [column] } },
      { title: "Keep only rows with null", op: { filter: `${name} IS NULL` } },
      ...(isNumber(type) || type === "Boolean" || type === "String"
        ? [
            {
              title: "Fill nulls",
              op: {
                fill_null: { columns: [column], value: isNumber(type) ? 0 : type === "String" ? "unknown" : false },
              },
            },
          ]
        : []),
    ];
  if (typeof value === "boolean")
    return [
      { title: `Keep rows with ${value}`, op: { filter: value ? name : `NOT ${name}` } },
      { title: `Remove rows with ${value}`, op: { filter: `${name} IS NOT ${value ? "TRUE" : "FALSE"}` } },
    ];
  if (typeof value === "string" && isMoment(type)) {
    const day = `DATE ${sqlText(value.slice(0, 10))}`;
    return [
      { title: "Keep rows of this day", op: { filter: `CAST(${name} AS DATE) = ${day}` } },
      { title: "Remove rows of this day", op: { filter: `CAST(${name} AS DATE) IS DISTINCT FROM ${day}` } },
      { title: "Keep rows from this day on", op: { filter: `CAST(${name} AS DATE) >= ${day}` } },
      { title: "Keep rows up to this day", op: { filter: `CAST(${name} AS DATE) <= ${day}` } },
    ];
  }
  // A whole number beyond this size was rounded on its way to the screen.
  const exact = typeof value === "number" && isNumber(type) && (!type.includes("Int") || Number.isSafeInteger(value));
  const ordered = exact || (typeof value === "string" && type === "Date");
  if (!ordered && !(typeof value === "string" && /^(String|Categorical|Enum)/.test(type))) return [];
  const written = typeof value === "number" ? String(value) : `${ordered ? "DATE " : ""}${sqlText(value)}`;
  const other = typeof value === "number" ? "0" : ordered ? "NULL" : "'new value'";
  return [
    { title: "Keep rows with this value", op: { filter: `${name} = ${written}` } },
    { title: "Remove rows with this value", op: { filter: `${name} IS DISTINCT FROM ${written}` } },
    ...(ordered
      ? [
          { title: "Keep rows from this value up", op: { filter: `${name} >= ${written}` } },
          { title: "Keep rows up to this value", op: { filter: `${name} <= ${written}` } },
        ]
      : []),
    { title: "Turn this value into null", op: { with_columns: { [column]: `NULLIF(${name}, ${written})` } } },
    {
      title: "Replace this value",
      op: { with_columns: { [column]: `CASE WHEN ${name} = ${written} THEN ${other} ELSE ${name} END` } },
    },
  ];
}
