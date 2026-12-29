import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { Field, FieldDescription, FieldError, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { inWords } from "../model/draft";

const COMMON = { hourly: "0 * * * *", daily: "0 5 * * *", weekly: "0 5 * * 1", monthly: "0 3 1 * *" };

/** A cron expression, with the common ones to choose from and the schedule in words. */
export function CronField({ value, onChange }: { value: string; onChange: (cron: string) => void }) {
  const words = inWords(value);
  const wrong = value !== "" && !words;
  return (
    <Field data-invalid={wrong}>
      <FieldLabel htmlFor="cron">
        <Trans>Schedule</Trans>
      </FieldLabel>
      <ToggleGroup
        type="single"
        variant="outline"
        size="sm"
        value={Object.entries(COMMON).find(([, common]) => common === value)?.[0] ?? ""}
        onValueChange={(name) => name && onChange(COMMON[name as keyof typeof COMMON])}
      >
        {Object.keys(COMMON).map((name) => (
          <ToggleGroupItem key={name} value={name} className="capitalize">
            {name}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <Input
        id="cron"
        aria-invalid={wrong}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="font-mono"
        placeholder="0 5 * * 1"
      />
      {wrong ? (
        <FieldError>
          <Trans>Five fields: minute, hour, day, month, weekday</Trans>
        </FieldError>
      ) : (
        <FieldDescription>{words ?? t`Minute, hour, day, month, weekday`}</FieldDescription>
      )}
    </Field>
  );
}
