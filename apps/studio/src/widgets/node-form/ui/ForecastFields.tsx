/** The controls of a `train_forecast` transform: what the columns mean, and how far the model looks ahead. */

import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { textOf } from "@/shared/lib/text";
import { Switch } from "@datenstrecke/ui/components/switch";

import { isNumber, isTime } from "../model/context";
import type { FieldProps } from "../model/field";
import { countries, numbersParse, takenBy } from "../model/forecast";
import { Choice, ColumnSelect, ColumnsSelect, TextInput, valueShow } from "./inputs";

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** One column. A column that has another task already is not offered. */
const ColumnField =
  (fits: (type: string) => boolean, placeholder: string) =>
  ({ node, name, value, set, columns, disabled, invalid, id }: FieldProps) => {
    const taken = takenBy(node.value, name);
    return (
      <ColumnSelect
        id={id}
        value={textOf(value)}
        onChange={set}
        columns={columns.filter((column) => fits(column.type) && !taken.includes(column.name))}
        placeholder={placeholder}
        disabled={disabled}
        invalid={invalid}
      />
    );
  };

export const TimeField = ColumnField(isTime, t`A column with a date or a time`);
export const NumberField = ColumnField(isNumber, t`A column with a number`);

/** Several columns with the same task. */
export function RoleField({ node, name, value, set, columns, disabled, id }: FieldProps) {
  const taken = takenBy(node.value, name);
  return (
    <ColumnsSelect
      id={id}
      value={list(value)}
      onChange={(next) => set(next.length ? next : undefined)}
      columns={columns.filter((column) => !taken.includes(column.name))}
      disabled={disabled}
    />
  );
}

/** Countries by their name. A part of one, such as DE-BY, is written in the YAML. */
export function HolidaysField({ value, set, disabled, id }: FieldProps) {
  return (
    <ColumnsSelect
      id={id}
      value={list(value)}
      onChange={(next) => set(next.length ? next : undefined)}
      columns={countries().map(({ code, name }) => ({ name: code, type: name }))}
      noun="country"
      disabled={disabled}
    />
  );
}

/** Whole numbers with commas between them. Without any, the engine chooses. */
export function NumbersField({ value, set, disabled, invalid, id }: FieldProps) {
  return (
    <TextInput
      id={id}
      value={list(value).join(", ")}
      onCommit={(next) => {
        const numbers = numbersParse(next);
        set(numbers.length ? numbers : undefined);
      }}
      placeholder={t`Chosen by the season`}
      disabled={disabled}
      invalid={invalid}
    />
  );
}

export function BlendField({ value, set, disabled, id }: FieldProps) {
  return (
    <Choice
      id={id}
      value={value === undefined || value === null ? "preset" : value ? "yes" : "no"}
      options={[
        { value: "preset", label: t`As the preset does` },
        { value: "yes", label: t`Yes, their average competes` },
        { value: "no", label: t`No` },
      ]}
      onChange={(next) => set(next === "preset" ? undefined : next === "yes")}
      disabled={disabled}
    />
  );
}

/** The range is on without a setting. Only an explicit `null` turns it off. */
export function RangeField({ value, set, schema, disabled, id }: FieldProps) {
  const usual = Number(schema.default);
  const on = value !== null;
  return (
    <div className="flex h-9 items-center gap-3 text-sm">
      <Switch
        id={id}
        checked={on}
        onCheckedChange={(next) => set(next ? undefined : null)}
        disabled={disabled ?? false}
      />
      {on && (
        <Trans>
          that holds
          <TextInput
            type="number"
            value={valueShow(value ?? usual)}
            onCommit={(next) => {
              const share = Number(next);
              set(share > 0 && share < 1 && share !== usual ? share : undefined);
            }}
            aria-label={t`Share of the cases`}
            className="w-20"
            disabled={disabled}
          />
          of the cases
        </Trans>
      )}
    </div>
  );
}
