import { t } from "@lingui/core/macro";
import { useState } from "react";

import { Combobox } from "@/shared/kit";
import { count } from "@/shared/lib/format";

import { type Operand, operandOf } from "../model/condition";
import { isLike } from "../model/context";
import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { Choice, ColumnsSelect } from "./inputs";

type Props = { column: string; type: string; disabled?: boolean | undefined };

/** The options of a column, looked up once somebody opens the list. */
function useSuggestions(column: string) {
  const [asked, setAsked] = useState(false);
  const { values, isFetching } = useColumnValues(asked ? column : "");
  return { values, isFetching, onOpen: () => setAsked(true) };
}

/** One value to compare a column with: one that the column holds, a parameter, another column, or anything typed. */
export function ValueInput({
  column,
  type,
  value,
  onChange,
  disabled,
}: Props & { value: Operand | undefined; onChange: (value: Operand) => void }) {
  const { columns, variables } = useStep();
  const { values, isFetching, onOpen } = useSuggestions(column);
  if (type === "Boolean")
    return (
      <Choice
        label={t`Value`}
        value={value?.text ?? ""}
        options={["true", "false"]}
        onChange={(text) => onChange({ kind: "boolean", text })}
        disabled={disabled}
      />
    );
  // A column can have the name of a value, so the two are told apart by a prefix.
  const prefix = "column:";
  return (
    <Combobox
      label={t`Value`}
      free
      value={value ? (value.kind === "column" ? prefix + value.text : value.text) : ""}
      onChange={(text) =>
        onChange(text.startsWith(prefix) ? { kind: "column", text: text.slice(prefix.length) } : operandOf(text, type))
      }
      onOpen={onOpen}
      placeholder={isFetching ? t`Looking up values…` : type.startsWith("Date") ? "2026-01-31" : t`Value`}
      options={[
        ...values.map((item) => ({ value: item.value, hint: count(item.count) })),
        ...variables.map((name) => ({ value: `\${${name}}`, hint: t`variable` })),
        ...columns
          .filter((item) => item.name !== column && isLike(item.type, type))
          .map((item) => ({ value: prefix + item.name, label: item.name, hint: t`column` })),
      ]}
      disabled={disabled}
    />
  );
}

/** Several values of a column. */
export function ValuesInput({
  column,
  value,
  onChange,
  disabled,
}: Omit<Props, "type"> & { value: string[]; onChange: (value: string[]) => void }) {
  const { values, onOpen } = useSuggestions(column);
  return (
    <ColumnsSelect
      noun="value"
      value={value}
      onChange={onChange}
      onOpen={onOpen}
      columns={values.map((item) => ({ name: item.value, type: count(item.count) }))}
      disabled={disabled}
    />
  );
}
