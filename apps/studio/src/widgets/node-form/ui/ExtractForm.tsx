import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { useState } from "react";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { Input } from "@datenstrecke/ui/components/input";

import { type Example, found, groups, patternsSuggest } from "../model/pattern";
import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { FieldRow } from "./FieldRow";
import { ColumnSelect, TextInput } from "./inputs";

type Props = { inner: Value; patch: (changes: Value) => void; errors: Diagnostic[] };
const SHOWN = 8;

/** A pattern, typed or found from the parts that somebody marks in values of the column. */
export function ExtractForm({ inner, patch, errors }: Props) {
  const { columns, disabled } = useStep();
  const column = textOf(inner.column);
  const pattern = textOf(inner.pattern);
  const names = Array.isArray(inner.into) ? inner.into.map(String) : [];
  const { values, isFetching } = useColumnValues(column, 200);
  const texts = values.map((item) => item.value);
  const [examples, setExamples] = useState<Example[]>([]);
  const suggestions = patternsSuggest(examples, texts);
  const texted = columns.filter((item) => item.type === "String");

  /** There is one new column for each pair of brackets, so the names follow the pattern. */
  const use = (next: string) => {
    const wanted = Math.max(groups(next), 1);
    const into = Array.from({ length: wanted }, (_, at) => names[at] ?? `${column || "part"}_${at + 1}`);
    patch({ pattern: next, into });
  };
  const mark = (input: HTMLInputElement) => {
    const [start, end] = [input.selectionStart ?? 0, input.selectionEnd ?? 0];
    if (start === end) return;
    const example = { text: input.value, start, end };
    const next = [...examples.filter((item) => item.text !== example.text), example];
    setExamples(next);
    const [best] = patternsSuggest(next, texts);
    if (best) use(best.pattern);
  };

  return (
    <>
      <FieldRow id="extract-column" label={t`Column`} errors={errors.filter((item) => item.field === "extract")}>
        <ColumnSelect
          id="extract-column"
          value={column}
          onChange={(next) => {
            setExamples([]);
            patch({ column: next });
          }}
          columns={texted.length ? texted : columns}
          disabled={disabled}
        />
      </FieldRow>
      {column && (
        <FieldRow
          label={t`Mark what you want`}
          hint={
            examples.length
              ? t`Mark the same part in another value to correct the pattern`
              : t`Select a part of a value with the mouse, or with Shift and the arrow keys`
          }
        >
          <ul className="divide-y rounded-lg border bg-secondary-background">
            {values.slice(0, SHOWN).map(({ value }) => {
              const parts = found(pattern, value);
              return (
                <li key={value} className="grid grid-cols-[1.4fr_1fr] items-center gap-3">
                  <Input
                    readOnly
                    value={value}
                    aria-label={t`A value of the column`}
                    disabled={disabled}
                    className="h-8 border-0 bg-transparent font-mono text-[0.8125rem] shadow-none md:text-[0.8125rem]"
                    onMouseUp={(event) => mark(event.currentTarget)}
                    onKeyUp={(event) => event.key === "Shift" && mark(event.currentTarget)}
                  />
                  <span className="truncate pr-3 font-mono text-[0.8125rem]" title={t`What the pattern finds`}>
                    {parts.some((part) => part !== null) ? (
                      parts.map((part, at) => (
                        <mark key={at} className="mr-1 rounded-sm bg-main px-1 text-main-foreground">
                          {part ?? "null"}
                        </mark>
                      ))
                    ) : (
                      <span className="text-muted-foreground/60">{pattern ? "null" : ""}</span>
                    )}
                  </span>
                </li>
              );
            })}
            {values.length === 0 && (
              <li className="p-3 text-sm text-muted-foreground">
                {isFetching ? t`Looking up values…` : t`No values to show. Write the pattern below`}
              </li>
            )}
          </ul>
        </FieldRow>
      )}
      {suggestions.length > 1 && (
        <FieldRow label={t`Patterns that fit`}>
          <div className="flex flex-wrap gap-2">
            {suggestions.map((item) => (
              <Button
                key={item.pattern}
                type="button"
                variant={item.pattern === pattern ? "default" : "outline"}
                size="sm"
                onClick={() => use(item.pattern)}
              >
                <span className="font-mono text-[0.8125rem]">{item.pattern}</span>
                <span className={cn("text-xs", item.pattern !== pattern && "text-muted-foreground")}>
                  <Trans>
                    {item.hits} of {texts.length}
                  </Trans>
                </span>
              </Button>
            ))}
          </div>
        </FieldRow>
      )}
      <FieldRow
        id="extract-pattern"
        label={t`Pattern`}
        hint={t`A regular expression. What its brackets find goes into the new columns`}
        errors={errors.filter((item) => item.field !== "extract")}
      >
        <TextInput
          id="extract-pattern"
          value={pattern}
          onCommit={use}
          placeholder="id=(\d+)"
          invalid={errors.length > 0}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label={names.length > 1 ? t`New columns` : t`New column`}>
        <div className="grid gap-2 sm:grid-cols-2">
          {names.map((name, index) => (
            <TextInput
              key={index}
              value={name}
              onCommit={(next) => patch({ into: names.map((item, at) => (at === index ? next : item)) })}
              aria-label={t`Column for bracket ${index + 1}`}
              disabled={disabled}
            />
          ))}
        </div>
      </FieldRow>
    </>
  );
}
