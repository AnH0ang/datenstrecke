import { SparklesIcon } from "lucide-react";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Button } from "@/shared/ui/button";

import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { FieldRow } from "./FieldRow";
import { GivenInput } from "./GivenInput";
import { ColumnSelect, Rows, TextInput, toMapping, valueParse, valueShow } from "./inputs";

type Props = { inner: Value; patch: (changes: Value) => void; errors: Diagnostic[] };

/** Old values with their new ones. The values that the column holds can be filled in. */
export function MapForm({ inner, patch, errors }: Props) {
  const { columns, disabled } = useStep();
  const column = textOf(inner.column);
  const { values } = useColumnValues(column);
  const mistakes = errors.filter((item) => item.field.startsWith("map_values.to"));
  const entries = Object.entries((inner.to ?? {}) as Value);
  const open = values.filter((item) => !entries.some(([old]) => old === item.value));
  return (
    <>
      <FieldRow id="map-column" label="Column" errors={errors.filter((item) => !mistakes.includes(item))}>
        <ColumnSelect
          id="map-column"
          value={column}
          onChange={(next) => patch({ column: next })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label="New values" errors={mistakes} hint="Old values are compared as text, so 1 is also the number 1">
        <Rows
          entries={entries}
          onChange={(next) => patch({ to: toMapping(next) })}
          add="Add a value"
          fresh={() => [open[0]?.value ?? "", ""]}
          disabled={disabled}
          row={([old, now], update) => (
            <>
              <Combobox
                free
                value={old}
                onChange={(next) => update([next, now])}
                options={values.map((item) => ({ value: item.value, hint: count(item.count) }))}
                placeholder="Old value"
                disabled={disabled}
              />
              <TextInput
                value={valueShow(now)}
                onCommit={(next) => update([old, valueParse(next)])}
                placeholder="New value"
                aria-label={`New value of ${old}`}
                disabled={disabled}
              />
            </>
          )}
        />
        {!disabled && open.length > 0 && (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="w-fit"
            onClick={() =>
              patch({
                to: toMapping([...entries, ...open.map((item) => [item.value, item.value] as [string, unknown])]),
              })
            }
          >
            <SparklesIcon /> Fill in the {open.length} {entries.length ? "other values" : "values"} of the column
          </Button>
        )}
      </FieldRow>
      <FieldRow label="All other values">
        <GivenInput
          nothing="stay as they are"
          value={inner.otherwise}
          onChange={(otherwise) => patch({ otherwise: otherwise ?? undefined })}
        />
      </FieldRow>
      <FieldRow id="map-into" label="New column" hint="Empty replaces the old values in their column">
        <TextInput
          id="map-into"
          value={textOf(inner.into)}
          onCommit={(into) => patch({ into: into || undefined })}
          placeholder={column}
          disabled={disabled}
        />
      </FieldRow>
    </>
  );
}
