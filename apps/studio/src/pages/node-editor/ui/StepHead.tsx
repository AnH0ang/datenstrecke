import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useId, useState } from "react";

import { opKey, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { Label } from "@datenstrecke/ui/components/label";
import { Switch } from "@datenstrecke/ui/components/switch";
import { Textarea } from "@datenstrecke/ui/components/textarea";
import { OPS, opTitle } from "@/widgets/node-form";

/** What every step has: its title, whether it is used, and what somebody wants to say about it. */
export function StepHead({
  op,
  number,
  disabled,
  onChange,
}: {
  op: Value;
  number: number;
  disabled: boolean;
  onChange: (op: Value) => void;
}) {
  const id = useId();
  // Written once the field is left, because every change of the text checks the project and reads the rows again.
  const [draft, setDraft] = useState<string | null>(null);
  const off = op.enabled === false;
  const set = (key: string, value: unknown) => {
    const { [key]: _, ...rest } = op;
    onChange(value === undefined ? rest : { ...rest, [key]: value });
  };
  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-extrabold">{opTitle(op)}</h1>
          <p className="text-sm text-muted-foreground">
            {[t`Step ${number}`, OPS[opKey(op)]?.hint].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="flex items-center gap-2 pt-1">
          <Label htmlFor={`${id}-on`}>{off ? t`Disabled` : t`Enabled`}</Label>
          <Switch
            id={`${id}-on`}
            aria-label={t`Use this step`}
            checked={!off}
            disabled={disabled}
            onCheckedChange={(on) => set("enabled", on ? undefined : false)}
          />
        </div>
      </div>
      {(!disabled || textOf(op.comment)) && (
        <Textarea
          rows={1}
          aria-label={t`Comment`}
          placeholder={t`Add a comment: what is this step for?`}
          value={draft ?? textOf(op.comment)}
          disabled={disabled}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => {
            if (draft !== null && draft !== textOf(op.comment)) set("comment", draft.trim() || undefined);
            setDraft(null);
          }}
          className="min-h-9 resize-none py-1.75"
        />
      )}
      {off && (
        <p className="text-sm text-muted-foreground" role="status">
          <Trans>This step is left out. The data goes through it unchanged, and builds skip it.</Trans>
        </p>
      )}
    </div>
  );
}
