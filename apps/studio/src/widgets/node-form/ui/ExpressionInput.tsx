import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { type KeyboardEvent, useId, useMemo, useRef, useState } from "react";

import { Textarea } from "@datenstrecke/ui/components/textarea";

import type { ColumnInfo } from "../model/context";
import { FUNCTIONS, type SqlFunction } from "../model/functions";
import { Example, FunctionHelp } from "./FunctionHelp";
import type { Common } from "./inputs";

const WORD = /[A-Za-z_$][\w.{}$]*$/;

type Option = { text: string; hint: string; of?: SqlFunction };

/** Polars SQL with completion of columns, functions and variables. */
export function ExpressionInput({
  value,
  onChange,
  columns,
  placeholder,
  disabled,
  invalid,
  id,
  variables = [],
  label,
}: Common & {
  value: string;
  onChange: (value: string) => void;
  columns: ColumnInfo[];
  placeholder?: string;
  variables?: string[];
  /** Its name, where no label of a field points to it. */
  label?: string;
}) {
  const field = useRef<HTMLTextAreaElement>(null);
  const [word, setWord] = useState<string | null>(null);
  const [at, setAt] = useState(0);
  const listId = useId();
  const found = useMemo(() => {
    if (word === null || !word) return [];
    const typed = word.toLowerCase();
    const starts = (text: string) => text.toLowerCase().startsWith(typed) && text !== word;
    const options: Option[] = [
      ...columns.filter((column) => starts(column.name)).map((column) => ({ text: column.name, hint: column.type })),
      ...variables
        .map((name) => `\${${name}}`)
        .filter((text) => starts(text) || starts(text.slice(2)))
        .map((text) => ({ text, hint: t`variable` })),
      ...FUNCTIONS.filter((item) => starts(item.name)).map((of) => ({ text: of.name, hint: t`function`, of })),
    ];
    return options.slice(0, 8);
  }, [word, columns, variables]);
  const read = () => {
    const target = field.current;
    if (!target || target.selectionStart !== target.selectionEnd) return setWord(null);
    setWord(WORD.exec(target.value.slice(0, target.selectionStart))?.[0] ?? null);
    return setAt(0);
  };
  /** Writes a text over what was typed of it, and puts the cursor where the next word goes. */
  const write = (text: string, over: number) => {
    const target = field.current;
    if (!target) return;
    const start = target.selectionStart - over;
    const cursor = start + (text.includes("|") ? text.indexOf("|") : text.length);
    onChange(value.slice(0, start) + text.replace("|", "") + value.slice(target.selectionEnd));
    setWord(null);
    requestAnimationFrame(() => {
      target.focus();
      target.setSelectionRange(cursor, cursor);
    });
  };
  const complete = (option: Option | undefined) => option && write(option.of?.insert ?? option.text, word?.length ?? 0);
  const keys = (event: KeyboardEvent) => {
    if (!found.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setAt((before) => (before + (event.key === "ArrowDown" ? 1 : found.length - 1)) % found.length);
    } else if (event.key === "Tab" || event.key === "Enter") {
      event.preventDefault();
      complete(found[at]);
    } else if (event.key === "Escape") {
      event.stopPropagation();
      setWord(null);
    }
  };
  return (
    <div className="relative w-full min-w-0">
      <Textarea
        ref={field}
        id={id}
        aria-label={label}
        rows={1}
        spellCheck={false}
        autoCapitalize="off"
        disabled={disabled}
        aria-invalid={invalid}
        aria-autocomplete="list"
        aria-controls={listId}
        placeholder={placeholder}
        value={value}
        className="min-h-9 resize-none py-1.75 pr-9 font-mono text-[0.8125rem] md:text-[0.8125rem]"
        onChange={(event) => {
          onChange(event.target.value);
          requestAnimationFrame(read);
        }}
        onKeyDown={keys}
        onBlur={() => setTimeout(() => setWord(null), 150)}
      />
      {!disabled && <FunctionHelp onPick={(item) => write(item.insert, 0)} />}
      {found.length > 0 && (
        <div className="absolute top-full left-0 z-50 mt-1 w-full min-w-56 rounded-md border bg-popover shadow-md">
          <div id={listId} role="listbox" className="max-h-60 overflow-auto p-1">
            {found.map((item, index) => (
              <div
                key={item.text}
                role="option"
                tabIndex={-1}
                aria-selected={index === at}
                className={cn(
                  "flex cursor-pointer items-center justify-between gap-3 rounded-sm border border-transparent px-2 py-1 font-mono text-[0.8125rem]",
                  index === at && "border-border on-main",
                )}
                onMouseDown={(event) => {
                  event.preventDefault();
                  complete(item);
                }}
              >
                <span className="truncate">{item.text}</span>
                <span className="shrink-0 font-sans text-xs text-muted-foreground">{item.hint}</span>
              </div>
            ))}
          </div>
          {found[at]?.of && (
            <div className="space-y-0.5 border-t px-3 py-2 text-xs">
              <span className="block text-muted-foreground">{found[at].of.hint}</span>
              <Example of={found[at].of} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
