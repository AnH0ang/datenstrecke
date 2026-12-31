import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { DicesIcon } from "lucide-react";
import { useId, useState } from "react";

import { count } from "@/shared/lib/format";
import { useStored } from "@/shared/lib/storage";
import { Button } from "@datenstrecke/ui/components/button";
import { Label } from "@datenstrecke/ui/components/label";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { RadioGroup, RadioGroupItem } from "@datenstrecke/ui/components/radio-group";

import type { ColumnInfo } from "../model/context";
import { ExpressionInput } from "./ExpressionInput";
import { FieldRow } from "./FieldRow";
import { Choice, ColumnSelect } from "./inputs";

type Kind = "first" | "last" | "random" | "key" | "filter";
export type SampleSetting = { kind: Kind; by: string; limit: number };

const FIRST: SampleSetting = { kind: "first", by: "", limit: 100_000 };
const KINDS: Record<Kind, { title: string; hint: string }> = {
  first: { title: t`First rows`, hint: t`The fastest, and enough when the order means nothing` },
  last: { title: t`Last rows`, hint: t`Such as the newest ones of a log` },
  random: { title: t`Random rows`, hint: t`From everywhere, and the same ones each time` },
  key: { title: t`Whole keys`, hint: t`All rows of some values of a column, so that joins and groups are complete` },
  filter: { title: t`Rows that fit`, hint: t`Only rows for which an expression is true, to look at rare ones` },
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
          <DicesIcon /> <Trans>Sample: {KINDS[value.kind].title}</Trans>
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
          aria-label={t`Which rows to read`}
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
          <FieldRow id={`${id}-by`} label={t`Column`}>
            <ColumnSelect
              id={`${id}-by`}
              value={draft.by}
              onChange={(by) => choose({ ...draft, by })}
              columns={columns}
            />
          </FieldRow>
        )}
        {draft.kind === "filter" && (
          <FieldRow id={`${id}-by`} label={t`Condition`}>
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
            <Trans>Rows of each input</Trans>
          </Label>
          <Choice
            id={`${id}-limit`}
            value={String(draft.limit)}
            options={[1_000, 10_000, 100_000, 1_000_000].map((rows) => ({ value: String(rows), label: count(rows) }))}
            onChange={(limit) => choose({ ...draft, limit: Number(limit) })}
          />
        </div>
        {draft.kind !== "first" && (
          <p className="text-xs text-muted-foreground">
            <Trans>Finding these rows reads the whole input.</Trans>
          </p>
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
            <Trans>Use this sample</Trans>
          </Button>
        )}
      </PopoverContent>
    </Popover>
  );
}
