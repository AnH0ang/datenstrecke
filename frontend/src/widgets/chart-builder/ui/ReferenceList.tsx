import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { IconButton } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";

import type { Reference } from "../model/spec";

type Draft = { value: string; label: string };
const draftOf = ({ value, label = "" }: Reference): Draft => ({ value: String(value), label });
const isNumber = (text: string) => text.trim() !== "" && Number.isFinite(Number(text));

type Props = { references: Reference[]; onChange: (references: Reference[]) => void };

/** The lines across a chart. One counts as soon as it has a number, and what is half typed stays here. */
export function ReferenceList({ references, onChange }: Props) {
  const [drafts, setDrafts] = useState(() => references.map(draftOf));
  const set = (next: Draft[]) => {
    setDrafts(next);
    onChange(
      next
        .filter((draft) => isNumber(draft.value))
        .map(({ value, label }) => (label ? { value: Number(value), label } : { value: Number(value) })),
    );
  };
  return (
    <div className="min-w-0 space-y-1.5">
      <Label asChild>
        <span>
          <Trans>Lines</Trans>
        </span>
      </Label>
      {drafts.map((draft, index) => (
        // A line has no name of its own.
        <div key={index} className="flex items-center gap-1.5">
          <Input
            value={draft.value}
            inputMode="decimal"
            placeholder={t`Value`}
            aria-label={t`Value of line ${index + 1}`}
            aria-invalid={draft.value !== "" && !isNumber(draft.value)}
            className="w-20 shrink-0"
            onChange={(event) => set(drafts.with(index, { ...draft, value: event.target.value }))}
          />
          <Input
            value={draft.label}
            placeholder={t`Name, such as Goal`}
            aria-label={t`Name of line ${index + 1}`}
            onChange={(event) => set(drafts.with(index, { ...draft, label: event.target.value }))}
          />
          <IconButton label={t`Remove the line`} onClick={() => set(drafts.toSpliced(index, 1))}>
            <XIcon />
          </IconButton>
        </div>
      ))}
      <Button variant="outline" size="sm" onClick={() => setDrafts([...drafts, { value: "", label: "" }])}>
        <PlusIcon /> <Trans>Add a line</Trans>
      </Button>
    </div>
  );
}
