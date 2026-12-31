import { t } from "@lingui/core/macro";
import { PlusIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";

import type { Reference } from "../model/spec";

type Draft = { value: string; label: string };
const draftOf = ({ value, label = "" }: Reference): Draft => ({ value: String(value), label });
const isNumber = (text: string) => text.trim() !== "" && Number.isFinite(Number(text));

type Props = {
  references: Reference[];
  onChange: (references: Reference[]) => void;
  /** A key figure has no axis to draw a line across. It is compared with one number, its goal. */
  goal?: boolean;
};

/** The lines across a chart. One counts as soon as it has a number, and what is half typed stays here. */
export function ReferenceList({ references, onChange, goal = false }: Props) {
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
        <span>{goal ? t`Goal` : t`Lines`}</span>
      </Label>
      {drafts.map((draft, index) => (
        // A line has no name of its own.
        <div key={index} className="flex items-center gap-1.5">
          <Input
            value={draft.value}
            inputMode="decimal"
            placeholder={t`Value`}
            aria-label={goal ? t`Value of the goal` : t`Value of line ${index + 1}`}
            aria-invalid={draft.value !== "" && !isNumber(draft.value)}
            className="w-20 shrink-0"
            onChange={(event) => set(drafts.with(index, { ...draft, value: event.target.value }))}
          />
          <Input
            value={draft.label}
            placeholder={t`Name, such as Goal`}
            aria-label={goal ? t`Name of the goal` : t`Name of line ${index + 1}`}
            onChange={(event) => set(drafts.with(index, { ...draft, label: event.target.value }))}
          />
          <IconButton
            label={goal ? t`Remove the goal` : t`Remove the line`}
            onClick={() => set(drafts.toSpliced(index, 1))}
          >
            <XIcon />
          </IconButton>
        </div>
      ))}
      {!(goal && drafts.length) && (
        <Button variant="outline" size="sm" onClick={() => setDrafts([...drafts, { value: "", label: "" }])}>
          <PlusIcon /> {goal ? t`Add a goal` : t`Add a line`}
        </Button>
      )}
    </div>
  );
}
