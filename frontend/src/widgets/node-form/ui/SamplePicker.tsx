import { DicesIcon } from "lucide-react";
import { useId, useState } from "react";

import { count } from "@/shared/lib/format";
import { useStored } from "@/shared/lib/storage";
import { Button } from "@/shared/ui/button";
import { Label } from "@/shared/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { RadioGroup, RadioGroupItem } from "@/shared/ui/radio-group";

import type { ColumnInfo } from "../model/context";
import { ExpressionInput } from "./ExpressionInput";
import { FieldRow } from "./FieldRow";
import { Choice, ColumnSelect } from "./inputs";

type Kind = "first" | "last" | "random" | "key" | "filter";
export type SampleSetting = { kind: Kind; by: string; limit: number };

const FIRST: SampleSetting = { kind: "first", by: "", limit: 100_000 };
const KINDS: Record<Kind, { title: string; hint: string }> = {
  first: { title: "First rows", hint: "The fastest, and enough when the order means nothing" },
  last: { title: "Last rows", hint: "Such as the newest ones of a log" },
  random: { title: "Random rows", hint: "From everywhere, and the same ones each time" },
  key: { title: "Whole keys", hint: "All rows of some values of a column, so that joins and groups are complete" },
  filter: { title: "Rows that fit", hint: "Only rows for which an expression is true, to look at rare ones" },
};

/** The sample that a person looks at a transform with. It is kept in the browser and changes no build. */
export function useSample(project: string, node: string) {
  const [setting, setSetting] = useStored<SampleSetting>(`sample:${project}:${node}`, FIRST);
  const { limit, ...sample } = setting;
  return { setting, setSetting, request: { limit, sample } };
}

/** Which rows of the inputs the preview reads. */
export function SamplePicker({
  value,
  onChange,
  columns,
  variables,
}: {
  value: SampleSetting;
  onChange: (value: SampleSetting) => void;
  /** The columns of the inputs. */
  columns: ColumnInfo[];
  variables: string[];
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  /** Takes a complete choice over at once. One that still needs a column or a condition waits for it. */
  const choose = (next: SampleSetting) => {
    setDraft(next);
    if (next.kind === "filter" || (next.kind === "key" && !next.by)) return;
    onChange(next);
  };
  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setDraft(value);
      }}
    >
      <PopoverTrigger asChild>
        <Button variant="ghost" size="xs">
          <DicesIcon /> Sample: {KINDS[value.kind].title.toLowerCase()}
        </Button>
      </PopoverTrigger>
      <PopoverContent
        side="top"
        align="end"
        className="max-h-(--radix-popover-content-available-height) w-96 max-w-[calc(100vw-2rem)] space-y-3 overflow-auto p-3"
      >
        <RadioGroup
          value={draft.kind}
          onValueChange={(kind) => choose({ ...draft, kind: kind as Kind, by: kind === value.kind ? value.by : "" })}
          aria-label="Which rows to read"
          className="gap-2"
        >
          {(Object.keys(KINDS) as Kind[]).map((kind) => (
            <label key={kind} htmlFor={`${id}-${kind}`} className="flex items-start gap-2.5 text-sm">
              <RadioGroupItem id={`${id}-${kind}`} value={kind} className="mt-0.5" />
              <span>
                <span className="block font-bold">{KINDS[kind].title}</span>
                <span className="block text-xs text-muted-foreground">{KINDS[kind].hint}</span>
              </span>
            </label>
          ))}
        </RadioGroup>
        {draft.kind === "key" && (
          <FieldRow id={`${id}-by`} label="Column">
            <ColumnSelect
              id={`${id}-by`}
              value={draft.by}
              onChange={(by) => choose({ ...draft, by })}
              columns={columns}
            />
          </FieldRow>
        )}
        {draft.kind === "filter" && (
          <FieldRow id={`${id}-by`} label="Condition">
            <ExpressionInput
              id={`${id}-by`}
              value={draft.by}
              onChange={(by) => setDraft({ ...draft, by })}
              columns={columns}
              variables={variables}
              placeholder="amount > 100"
            />
          </FieldRow>
        )}
        <div className="flex items-center gap-3">
          <Label htmlFor={`${id}-limit`} className="shrink-0">
            Rows of each input
          </Label>
          <Choice
            id={`${id}-limit`}
            value={String(draft.limit)}
            options={[1_000, 10_000, 100_000, 1_000_000].map((rows) => ({ value: String(rows), label: count(rows) }))}
            onChange={(limit) => choose({ ...draft, limit: Number(limit) })}
          />
        </div>
        {draft.kind !== "first" && (
          <p className="text-xs text-muted-foreground">Finding these rows reads the whole input.</p>
        )}
        {draft.kind === "filter" && (
          <Button
            size="sm"
            disabled={!draft.by.trim()}
            onClick={() => {
              onChange(draft);
              setOpen(false);
            }}
          >
            Use this sample
          </Button>
        )}
      </PopoverContent>
    </Popover>
  );
}
