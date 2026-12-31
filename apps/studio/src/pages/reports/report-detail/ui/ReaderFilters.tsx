import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CheckIcon, ChevronDownIcon, TriangleAlertIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { Hint } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@datenstrecke/ui/components/command";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

import { choiceSet, choiceText, spansOf } from "../model/choices";
import type { Choice } from "../model/search";
import type { FilterAnswer } from "../model/use-report";

type Props = {
  filters: FilterAnswer[];
  choices: Choice[];
  onChange: (choices: Choice[]) => void;
};

/** What a reader can narrow the page down to. It stays in view while the page scrolls below it. */
export function ReaderFilters({ filters, choices, onChange }: Props) {
  if (!filters.length) return null;
  return (
    <div
      role="group"
      aria-label={t`Filters`}
      className="sticky top-0 z-30 -mx-6 -my-3 flex flex-wrap items-center gap-2 bg-background px-6 py-3 print:static print:my-0"
    >
      {filters.map((filter) => {
        const choice = choices.find(({ column }) => column === filter.column);
        const text = choiceText(filter, choice);
        const set = (next: Omit<Choice, "column">) => onChange(choiceSet(choices, { column: filter.column, ...next }));
        if (filter.error)
          return (
            <Hint key={filter.column} text={filter.error}>
              <span tabIndex={0} className="flex items-center gap-1.5 text-xs text-warning-ink">
                <TriangleAlertIcon className="size-3.5" /> {filter.label}
              </span>
            </Hint>
          );
        return (
          <Popover key={filter.column}>
            <PopoverTrigger asChild>
              <Button
                variant="outline"
                size="sm"
                className={cn("max-w-72", text ? "border-ring ring-1 ring-ring" : "print:hidden")}
              >
                <span className="truncate">
                  {filter.label}
                  {text && <span className="font-bold">: {text}</span>}
                </span>
                <ChevronDownIcon className="opacity-50 print:hidden" />
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" className={filter.kind === "choice" ? "w-64 p-0" : "w-72"}>
              {filter.kind === "choice" ? (
                <Values filter={filter} chosen={choice?.values ?? []} onChange={(values) => set({ values })} />
              ) : (
                <Span filter={filter} choice={choice} onChange={set} />
              )}
            </PopoverContent>
          </Popover>
        );
      })}
      {choices.length > 0 && (
        <Button variant="ghost" size="sm" className="print:hidden" onClick={() => onChange([])}>
          <XIcon /> <Trans>Clear</Trans>
        </Button>
      )}
    </div>
  );
}

function Values({
  filter,
  chosen,
  onChange,
}: {
  filter: FilterAnswer;
  chosen: string[];
  onChange: (values: string[]) => void;
}) {
  const [typed, setTyped] = useState("");
  // One that a link names may not be among the first values.
  const values = [...new Set([...filter.values, ...chosen])];
  const free = filter.more && typed.trim() !== "" && !values.includes(typed.trim());
  const toggle = (value: string) =>
    onChange(chosen.includes(value) ? chosen.filter((other) => other !== value) : [...chosen, value]);
  return (
    <Command>
      <CommandInput placeholder={t`Search…`} value={typed} onValueChange={setTyped} />
      <CommandList>
        <CommandEmpty>
          <Trans>Nothing found</Trans>
        </CommandEmpty>
        <CommandGroup>
          {values.map((value) => (
            <CommandItem key={value} value={value} aria-checked={chosen.includes(value)} onSelect={() => toggle(value)}>
              <CheckIcon className={chosen.includes(value) ? "opacity-100" : "opacity-0"} />
              <span className="truncate">{value || t`(empty)`}</span>
            </CommandItem>
          ))}
          {free && (
            <CommandItem value={typed} onSelect={() => toggle(typed.trim())}>
              <CheckIcon className="opacity-0" /> <Trans>Use “{typed.trim()}”</Trans>
            </CommandItem>
          )}
        </CommandGroup>
      </CommandList>
      {filter.more && (
        <p className="border-t px-3 py-2 text-xs text-muted-foreground">
          <Trans>The first {filter.values.length} values. Type another one in full to use it.</Trans>
        </p>
      )}
    </Command>
  );
}

function Span({
  filter,
  choice,
  onChange,
}: {
  filter: FilterAnswer;
  choice: Choice | undefined;
  onChange: (change: Omit<Choice, "column">) => void;
}) {
  const time = filter.kind === "time";
  const { low = "", high = "" } = choice ?? {};
  return (
    <div className="space-y-4">
      {time && (
        <div className="grid gap-1">
          {spansOf(filter).map((span) => (
            <Button
              key={span.label}
              variant={span.low === low && !high ? "secondary" : "ghost"}
              size="sm"
              className="justify-start"
              onClick={() => onChange({ low: span.low })}
            >
              {span.label}
            </Button>
          ))}
        </div>
      )}
      <div className="grid grid-cols-2 gap-2">
        <End
          title={t`From`}
          value={low}
          filter={filter}
          other={filter.low}
          onChange={(next) => onChange({ low: next, high })}
        />
        <End
          title={t`To`}
          value={high}
          filter={filter}
          other={filter.high}
          onChange={(next) => onChange({ low, high: next })}
        />
      </div>
    </div>
  );
}

/** One end of a span. It counts once the field is left or Enter is pressed, because each one asks the server. */
function End({
  title,
  value,
  filter,
  other,
  onChange,
}: {
  title: string;
  value: string;
  filter: FilterAnswer;
  /** What it is when nobody chooses it. */
  other: string;
  onChange: (value: string) => void;
}) {
  const [text, setText] = useState(value);
  const [before, setBefore] = useState(value);
  // Another span was chosen above.
  if (before !== value) {
    setBefore(value);
    setText(value);
  }
  const time = filter.kind === "time";
  const valid = text === "" || time || Number.isFinite(Number(text));
  const done = () => valid && text !== value && onChange(text);
  return (
    <Label className="grid gap-1.5 text-xs">
      {title}
      <Input
        type={time ? "date" : "text"}
        inputMode={time ? undefined : "decimal"}
        className="h-8"
        value={text}
        aria-invalid={!valid}
        {...(time ? { min: filter.low, max: filter.high } : { placeholder: other })}
        onChange={(event) => setText(event.target.value)}
        onBlur={done}
        onKeyDown={(event) => event.key === "Enter" && done()}
      />
    </Label>
  );
}
