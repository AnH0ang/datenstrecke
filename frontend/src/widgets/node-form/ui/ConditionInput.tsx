import { PlusIcon, XIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { IconButton } from "@/shared/kit";
import { Button } from "@/shared/ui/button";

import {
  type Condition,
  conditionRead,
  conditionWrite,
  type Operator,
  operandOf,
  operatorLabel,
  operatorsFor,
  takes,
  type Term,
  valuesPut,
} from "../model/condition";
import { useStep } from "../model/step";
import { ExpressionInput } from "./ExpressionInput";
import { Choice, ColumnSelect, TextInput } from "./inputs";
import { ValueInput, ValuesInput } from "./ValueInput";

const EMPTY: Term = { column: "", operator: "eq", values: [] };
/** What is typed for these is a part of a value, so the values of the column are no help. */
const PARTIAL = new Set<Operator>(["contains", "not_contains", "starts", "ends", "matches"]);

type Props = {
  value: string;
  onChange: (value: string) => void;
  /** The word in front of the first row. */
  lead?: string;
  id?: string | undefined;
  invalid?: boolean | undefined;
};

/**
 * A condition in rows of column, operator and value. The flow file holds the expression that they stand for,
 * so one that says more than rows can show is edited as text.
 */
export function ConditionInput({ value, onChange, lead = "Where", id, invalid }: Props) {
  const { columns, variables, disabled } = useStep();
  const read = useMemo(() => conditionRead(value), [value]);
  const [typing, setTyping] = useState(false);
  /** Rows that are not finished stand only here. They count as long as the text is the one that they gave. */
  const [draft, setDraft] = useState<{ condition: Condition; text: string } | null>(null);

  if (typing || !read)
    return (
      <div className="w-full space-y-2">
        <ExpressionInput
          id={id}
          label="Condition"
          value={value}
          onChange={(text) => {
            // It stays a text while somebody types, also once rows could show it.
            setTyping(true);
            onChange(text);
          }}
          columns={columns}
          variables={variables}
          placeholder="amount > 100 AND kind = 'purchase'"
          invalid={invalid}
          disabled={disabled}
        />
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-muted-foreground"
          disabled={!read}
          onClick={() => setTyping(false)}
        >
          {read ? "Edit it in rows instead" : "This says more than rows can show"}
        </Button>
      </div>
    );

  const condition = draft?.text === value ? draft.condition : read;
  const terms = condition.terms.length ? condition.terms : [EMPTY];
  const save = (next: Condition) => {
    const text = conditionWrite(next);
    setDraft({ condition: next, text });
    if (text !== value) onChange(text);
  };
  const put = (index: number, term: Term) =>
    save({ ...condition, terms: terms.map((item, at) => (at === index ? term : item)) });
  const typeOf = (name: string) => columns.find((item) => item.name === name)?.type ?? "";

  return (
    <div className="@container w-full space-y-2" id={id}>
      {terms.map((term, index) => {
        const type = typeOf(term.column);
        const wanted = takes(term.operator);
        const known = operatorsFor(type);
        const operators = known.includes(term.operator) ? known : [term.operator, ...known];
        return (
          <div
            key={index}
            role="group"
            aria-label={`Condition ${index + 1}`}
            className="flex flex-wrap items-start gap-2 @lg:flex-nowrap"
          >
            {index === 1 ? (
              <Choice
                label="And, or"
                className="w-18 shrink-0"
                value={condition.join}
                options={[
                  { value: "AND", label: "and" },
                  { value: "OR", label: "or" },
                ]}
                onChange={(join) => save({ ...condition, join: join as Condition["join"] })}
                disabled={disabled}
              />
            ) : (
              <span className="flex h-9 w-18 shrink-0 items-center px-3 text-sm text-muted-foreground">
                {index === 0 ? lead : condition.join.toLowerCase()}
              </span>
            )}
            <div className="min-w-32 flex-1">
              <ColumnSelect
                label="Column"
                value={term.column}
                onChange={(column) => {
                  const next = typeOf(column);
                  const operator = operatorsFor(next).includes(term.operator) ? term.operator : "eq";
                  // Values stay when the new column can be compared with them.
                  put(index, { column, operator, values: next === type ? term.values : [] });
                }}
                columns={columns}
                disabled={disabled}
              />
            </div>
            <Choice
              label="Operator"
              className="w-40 shrink-0"
              value={term.operator}
              options={operators.map((operator) => ({ value: operator, label: operatorLabel(operator, type) }))}
              onChange={(next) => {
                const operator = next as Operator;
                const kept = { none: 0, one: 1, two: 2, many: term.values.length }[takes(operator)];
                put(index, { ...term, operator, values: term.values.slice(0, kept) });
              }}
              disabled={disabled}
            />
            <div className="flex min-w-32 flex-1 items-start gap-2">
              {wanted === "many" ? (
                <div className="pt-1.5">
                  <ValuesInput
                    column={term.column}
                    value={term.values.map((item) => item.text)}
                    onChange={(values) => put(index, { ...term, values: values.map((text) => operandOf(text, type)) })}
                    disabled={disabled}
                  />
                </div>
              ) : PARTIAL.has(term.operator) ? (
                <TextInput
                  value={term.values[0]?.text ?? ""}
                  onCommit={(text) => put(index, { ...term, values: [{ kind: "text", text }] })}
                  placeholder={term.operator === "matches" ? "^A\\d+$" : "Text"}
                  aria-label="Value"
                  disabled={disabled}
                />
              ) : (
                Array.from({ length: { none: 0, one: 1, two: 2 }[wanted] }, (_, place) => (
                  <ValueInput
                    key={place}
                    column={term.column}
                    type={type}
                    value={term.values[place]}
                    onChange={(operand) => put(index, { ...term, values: valuesPut(term.values, place, operand) })}
                    disabled={disabled}
                  />
                ))
              )}
            </div>
            {!disabled && (
              <IconButton
                label="Remove the condition"
                type="button"
                size="icon"
                onClick={() => save({ ...condition, terms: terms.filter((_, other) => other !== index) })}
              >
                <XIcon />
              </IconButton>
            )}
          </div>
        );
      })}
      {!disabled && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => save({ ...condition, terms: [...terms, EMPTY] })}
          >
            <PlusIcon /> Add a condition
          </Button>
          <Button
            type="button"
            variant="link"
            size="sm"
            className="h-auto p-0 text-muted-foreground"
            onClick={() => setTyping(true)}
          >
            Write an expression instead
          </Button>
        </div>
      )}
    </div>
  );
}
