import { t } from "@lingui/core/macro";

import {
  type Operator,
  operandOf,
  operatorLabel,
  operatorsFor,
  takes,
  type Term,
  UNITS,
  valuesPut,
} from "../model/condition";
import { useStep } from "../model/step";
import { Choice, ColumnSelect, TextInput } from "./inputs";
import { ValueInput, ValuesInput } from "./ValueInput";

/** What is typed for these is a part of a value, so the values of the column are no help. */
const PARTIAL = new Set<Operator>(["contains", "not_contains", "starts", "ends", "matches"]);

type Props = { term: Term; onChange: (term: Term) => void };

/** One comparison: a column, an operator, and the values that it needs. */
export function ConditionRow({ term, onChange }: Props) {
  const { columns, disabled } = useStep();
  const typeOf = (name: string) => columns.find((item) => item.name === name)?.type ?? "";
  const type = typeOf(term.column);
  const known = operatorsFor(type);
  const operators = known.includes(term.operator) ? known : [term.operator, ...known];
  return (
    <>
      <div className="min-w-32 flex-1">
        <ColumnSelect
          label={t`Column`}
          value={term.column}
          onChange={(column) => {
            const next = typeOf(column);
            const operator = operatorsFor(next).includes(term.operator) ? term.operator : "eq";
            // Values stay when the new column can be compared with them.
            onChange({ column, operator, values: next === type ? term.values : [] });
          }}
          columns={columns}
          disabled={disabled}
        />
      </div>
      <Choice
        label={t`Operator`}
        className="w-40 max-w-full shrink-0"
        value={term.operator}
        options={operators.map((operator) => ({ value: operator, label: operatorLabel(operator, type) }))}
        onChange={(next) => {
          const operator = next as Operator;
          onChange({ ...term, operator, values: valuesKept(term, operator) });
        }}
        disabled={disabled}
      />
      <div className="flex min-w-32 flex-1 items-start gap-2">
        <Values term={term} type={type} onChange={(values) => onChange({ ...term, values })} />
      </div>
    </>
  );
}

/** What is left of the values when another operator is chosen. */
function valuesKept({ operator: before, values }: Term, operator: Operator): Term["values"] {
  const [old, wanted] = [takes(before), takes(operator)];
  if (wanted === "span") return [{ kind: "number", text: "3" }, unitOf(values)];
  if (wanted === "unit") return [unitOf(values)];
  if (old === "span" || old === "unit") return [];
  return values.slice(0, { none: 0, one: 1, two: 2, many: values.length }[wanted]);
}

const unitOf = (values: Term["values"]) =>
  values.find((item) => item.kind === "unit") ?? { kind: "unit", text: "month" };

function Values({ term, type, onChange }: { term: Term; type: string; onChange: (values: Term["values"]) => void }) {
  const { disabled } = useStep();
  const { column, operator, values } = term;
  const wanted = takes(operator);
  if (wanted === "none") return null;
  if (wanted === "many")
    return (
      <div className="pt-1.5">
        <ValuesInput
          column={column}
          value={values.map((item) => item.text)}
          onChange={(next) => onChange(next.map((text) => operandOf(text, type)))}
          disabled={disabled}
        />
      </div>
    );
  if (wanted === "span" || wanted === "unit") {
    const place = wanted === "span" ? 1 : 0;
    const many = wanted === "span" && values[0]?.text !== "1";
    return (
      <>
        {wanted === "span" && (
          <TextInput
            type="number"
            className="w-18 shrink-0"
            value={values[0]?.text ?? ""}
            onCommit={(text) => onChange(valuesPut(values, 0, { kind: "number", text }))}
            aria-label={t`Number`}
            disabled={disabled}
          />
        )}
        <Choice
          label={t`Unit`}
          value={values[place]?.text ?? ""}
          options={UNITS.map((unit) => ({ value: unit, label: many ? `${unit}s` : unit }))}
          onChange={(text) => onChange(valuesPut(values, place, { kind: "unit", text }))}
          disabled={disabled}
        />
      </>
    );
  }
  if (PARTIAL.has(operator))
    return (
      <TextInput
        value={values[0]?.text ?? ""}
        onCommit={(text) => onChange([{ kind: "text", text }])}
        placeholder={operator === "matches" ? "^A\\d+$" : t`Text`}
        aria-label={t`Value`}
        disabled={disabled}
      />
    );
  return Array.from({ length: wanted === "two" ? 2 : 1 }, (_, place) => (
    <ValueInput
      key={place}
      column={column}
      type={type}
      value={values[place]}
      onChange={(operand) => onChange(valuesPut(values, place, operand))}
      disabled={disabled}
    />
  ));
}
