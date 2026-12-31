import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { Field, FieldDescription, FieldError, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { inWords } from "../model/schedule";

const COMMON = { hourly: "0 * * * *", daily: "0 5 * * *", weekly: "0 5 * * 1", monthly: "0 3 1 * *" };
const COMMON_TITLES = { hourly: t`Hourly`, daily: t`Daily`, weekly: t`Weekly`, monthly: t`Monthly` };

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
        {Object.entries(COMMON_TITLES).map(([name, title]) => (
          <ToggleGroupItem key={name} value={name}>
            {title}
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
