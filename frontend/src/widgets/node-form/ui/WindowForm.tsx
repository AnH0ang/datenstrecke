import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

import { isNumber } from "../model/context";
import { useStep } from "../model/step";
import { FieldRow } from "./FieldRow";
import { Choice, ColumnSelect, ColumnsSelect, Rows, TextInput, toMapping, valueShow } from "./inputs";
import { OrderInput } from "./OrderInput";

type Term = { function: string; column?: string; rows?: number };
type Props = { inner: Value; patch: (changes: Value) => void; errors: Diagnostic[] };

/** What a window can compute: whether it reads a column, and what a number of rows means for it. */
const FUNCTIONS: Record<string, { label: string; column?: boolean; rows?: string }> = {
  row_number: { label: "Number of the row" },
  rank: { label: "Rank" },
  dense_rank: { label: "Rank without gaps" },
  lag: { label: "Value of an earlier row", column: true, rows: "rows back" },
  lead: { label: "Value of a later row", column: true, rows: "rows ahead" },
  difference: { label: "Difference to an earlier row", column: true, rows: "rows back" },
  running_sum: { label: "Running total", column: true },
  running_mean: { label: "Running mean", column: true },
  running_min: { label: "Smallest so far", column: true },
  running_max: { label: "Largest so far", column: true },
  moving_sum: { label: "Moving total", column: true, rows: "rows" },
  moving_mean: { label: "Moving mean", column: true, rows: "rows" },
  moving_min: { label: "Moving minimum", column: true, rows: "rows" },
  moving_max: { label: "Moving maximum", column: true, rows: "rows" },
  sum: { label: "Total of the group", column: true },
  mean: { label: "Mean of the group", column: true },
  min: { label: "Minimum of the group", column: true },
  max: { label: "Maximum of the group", column: true },
  count: { label: "Number of rows in the group" },
  share: { label: "Share of the group's total", column: true },
};
const ANY_TYPE = new Set(["lag", "lead"]);
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

export function WindowForm({ inner, patch, errors }: Props) {
  const { columns, disabled } = useStep();
  const numbers = columns.filter((column) => isNumber(column.type));
  const entries = Object.entries((inner.add ?? {}) as Record<string, Term>);
  return (
    <>
      <FieldRow label="Within each" hint="Empty takes all rows as one group">
        <ColumnsSelect
          value={list(inner.by)}
          onChange={(by) => patch({ by: by.length ? by : undefined })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label="In the order of" hint="What is earlier and later. Empty takes the rows as they are">
        <OrderInput
          value={list(typeof inner.order === "string" ? [inner.order] : inner.order)}
          onChange={(order) => patch({ order: order.length ? order : undefined })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label="New columns" errors={errors}>
        <div className="@container">
          <Rows<Term>
            entries={entries}
            onChange={(next) => patch({ add: toMapping(next) })}
            add="Add a column"
            fresh={() => [`column_${entries.length + 1}`, { function: "row_number" }]}
            disabled={disabled}
            row={([name, term], update) => {
              const known = FUNCTIONS[term.function];
              return (
                <div className="grid flex-1 grid-cols-2 gap-2 @lg:grid-cols-[1fr_1.4fr_1fr_auto]">
                  <TextInput
                    value={name}
                    onCommit={(next) => update([next, term])}
                    aria-label="Name of the new column"
                    disabled={disabled}
                  />
                  <Choice
                    value={term.function}
                    options={Object.entries(FUNCTIONS).map(([value, { label }]) => ({ value, label }))}
                    onChange={(next) => {
                      const chosen = FUNCTIONS[next];
                      const column = term.column ?? numbers[0]?.name ?? "";
                      update([
                        name,
                        {
                          function: next,
                          ...(chosen?.column ? { column } : {}),
                          ...(next.startsWith("moving_") ? { rows: term.rows ?? 7 } : {}),
                        },
                      ]);
                    }}
                    disabled={disabled}
                  />
                  {known?.column ? (
                    <ColumnSelect
                      value={textOf(term.column)}
                      onChange={(column) => update([name, { ...term, column }])}
                      columns={ANY_TYPE.has(term.function) ? columns : numbers}
                      disabled={disabled}
                    />
                  ) : (
                    <span />
                  )}
                  {known?.rows ? (
                    <label className="flex items-center gap-2 text-sm whitespace-nowrap">
                      <TextInput
                        type="number"
                        className="w-18"
                        value={valueShow(term.rows ?? 1)}
                        onCommit={(next) =>
                          update([name, { ...term, rows: Math.max(1, Math.round(Number(next) || 1)) }])
                        }
                        disabled={disabled}
                      />
                      {known.rows}
                    </label>
                  ) : (
                    <span />
                  )}
                </div>
              );
            }}
          />
        </div>
      </FieldRow>
    </>
  );
}
