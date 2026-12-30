import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { Fragment } from "react";

import type { Value } from "@/entities/flow";

import { type Common, TextInput, valueShow } from "./inputs";

/** The number in a field. An empty one is no bound. */
export const amount = (text: string) => (text.trim() === "" ? undefined : Number(text));
export const cleaned = (value: Value) =>
  Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined));

/** Says of a row of fields whether the check fails or only warns there. */
export const Verdict = ({ warns, children }: { warns: boolean; children: string }) => (
  <span className="flex items-center gap-2 whitespace-nowrap">
    <span className={cn("size-3 shrink-0 rounded-full border-[1.5px]", warns ? "bg-warning" : "bg-destructive")} />
    {children}
  </span>
);

/** A check with one limit: beyond it the check fails, and beyond a smaller one it warns. */
export function LimitInput({
  value,
  field,
  word,
  unit,
  placeholder,
  text,
  warns,
  onChange,
  disabled,
}: Common & {
  value: Value;
  /** The limit from which it fails. The other one is always `warn`. */
  field: string;
  /** Such as "above": fails above, warns above. */
  word: string;
  /** What stands behind the number. */
  unit?: string;
  placeholder?: string;
  /** The limit is a text such as 2d, not a number. */
  text?: boolean;
  /** The check only warns, so one limit is enough. */
  warns: boolean;
  onChange: (value: Value) => void;
}) {
  const parse = (next: string) => (text ? next.trim() || undefined : amount(next));
  const rows = [
    { name: field, hint: placeholder ?? "", isWarning: warns },
    ...(warns ? [] : [{ name: "warn", hint: t`optional`, isWarning: true }]),
  ];
  return (
    <div className="grid grid-cols-[auto_7rem_minmax(0,1fr)] items-center gap-x-2 gap-y-1.5 text-sm">
      {rows.map(({ name, hint, isWarning }) => {
        const title = isWarning ? t`Warns ${word}` : t`Fails ${word}`;
        return (
          <Fragment key={name}>
            <Verdict warns={isWarning}>{title}</Verdict>
            <TextInput
              type={text ? "text" : "number"}
              value={valueShow(value[name])}
              onCommit={(next) => onChange(cleaned({ ...value, [name]: parse(next) }))}
              placeholder={hint}
              aria-label={title}
              disabled={disabled}
            />
            <span className="text-muted-foreground">{unit}</span>
          </Fragment>
        );
      })}
    </div>
  );
}
