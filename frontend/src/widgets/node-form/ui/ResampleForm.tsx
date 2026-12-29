import { t } from "@lingui/core/macro";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

import { isNumber } from "../model/context";
import { useStep } from "../model/step";
import { FieldRow } from "./FieldRow";
import { Choice, ColumnSelect, ColumnsSelect, Rows, toMapping } from "./inputs";

type Stepped = { aggregate: string; fill?: string };
type Props = { inner: Value; patch: (changes: Value) => void; errors: Diagnostic[] };

const STEPS = ["minute", "hour", "day", "week", "month", "quarter", "year"];
const AGGREGATES = [
  { value: "sum", label: t`Total` },
  { value: "mean", label: t`Mean` },
  { value: "min", label: t`Smallest` },
  { value: "max", label: t`Largest` },
  { value: "first", label: t`First in time` },
  { value: "last", label: t`Last in time` },
  { value: "count", label: t`Number of values` },
];
const EMPTY = "empty";
const FILLS = [
  { value: EMPTY, label: t`Leave gaps empty` },
  { value: "zero", label: t`Fill gaps with 0` },
  { value: "forward", label: t`Take the value before` },
  { value: "backward", label: t`Take the value after` },
  { value: "linear", label: t`Draw a line between` },
];
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** Regular steps of time: how long they are, and for each column how rows become one and what a gap gets. */
export function ResampleForm({ inner, patch, errors }: Props) {
  const { columns, disabled } = useStep();
  const times = columns.filter((column) => column.type.startsWith("Date"));
  const taken = [textOf(inner.column), ...list(inner.by)];
  const free = columns.filter((column) => !taken.includes(column.name));
  const entries = Object.entries((inner.values ?? {}) as Record<string, Stepped>);
  const date = columns.find((column) => column.name === inner.column)?.type === "Date";
  return (
    <>
      <FieldRow label={t`Date or time`}>
        <ColumnSelect
          label={t`Date or time`}
          value={textOf(inner.column)}
          onChange={(column) => patch({ column })}
          columns={times.length ? times : columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow
        label={t`One row for each`}
        hint={t`From the first to the last one that the rows have. Weeks start on Monday`}
      >
        <Choice
          label={t`One row for each`}
          value={textOf(inner.every, "day")}
          options={date ? STEPS.slice(2) : STEPS}
          onChange={(every) => patch({ every })}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label={t`Within each`} hint={t`Each one gets steps of its own. Empty takes all rows as one group`}>
        <ColumnsSelect
          value={list(inner.by)}
          onChange={(by) => patch({ by: by.length ? by : undefined })}
          columns={columns.filter((column) => column.name !== inner.column)}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label={t`Values`} hint={t`Columns that are not here are left out`} errors={errors}>
        <div className="@container">
          <Rows<Stepped>
            entries={entries}
            onChange={(next) => patch({ values: toMapping(next) })}
            add={t`Add a column`}
            fresh={() => {
              const left = free.filter((column) => !entries.some(([name]) => name === column.name));
              const next = left.find((column) => isNumber(column.type)) ?? left[0];
              return [next?.name ?? "", { aggregate: next && isNumber(next.type) ? "mean" : "count" }];
            }}
            disabled={disabled}
            row={([name, value], update) => (
              <div className="grid min-w-0 flex-1 gap-2 @md:grid-cols-3">
                <ColumnSelect
                  label={t`Column`}
                  value={name}
                  onChange={(next) => update([next, value])}
                  columns={free}
                  disabled={disabled}
                />
                <Choice
                  label={t`Several rows of a step`}
                  value={value.aggregate}
                  options={AGGREGATES}
                  onChange={(aggregate) => update([name, { ...value, aggregate }])}
                  disabled={disabled}
                />
                <Choice
                  label={t`A step without a value`}
                  value={value.fill ?? EMPTY}
                  options={FILLS}
                  onChange={(fill) =>
                    update([name, { aggregate: value.aggregate, ...(fill === EMPTY ? {} : { fill }) }])
                  }
                  disabled={disabled}
                />
              </div>
            )}
          />
        </div>
      </FieldRow>
    </>
  );
}
