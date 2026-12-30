import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import type { Value } from "@/entities/flow";

import { Choice, type Common } from "./inputs";
import { LimitInput } from "./LimitInput";

/** How many rows may break a rule. */
export function ToleranceInput({
  value,
  onChange,
  warns,
  disabled,
}: Common & {
  value: Value | undefined;
  onChange: (value: Value | undefined) => void;
  /** The check only warns. */
  warns: boolean;
}) {
  const unit = value === undefined ? "none" : "share" in value ? "share" : "rows";
  return (
    <div className="space-y-2 text-sm">
      <div className="flex items-center gap-2 whitespace-nowrap">
        <span>
          <Trans>Rows that may break it</Trans>
        </span>
        <Choice
          className="h-8 min-w-0 flex-1"
          label={t`Rows that may break it`}
          value={unit}
          options={[
            { value: "none", label: t`none` },
            { value: "share", label: t`a share` },
            { value: "rows", label: t`a number` },
          ]}
          onChange={(next) => onChange(next === "none" ? undefined : next === "share" ? { share: 0.01 } : { rows: 10 })}
          disabled={disabled}
        />
      </div>
      {value && (
        <LimitInput
          value={value}
          field={unit}
          word={t`above`}
          unit={unit === "share" ? t`0.01 is 1%` : t`rows`}
          warns={warns && !("warn" in value)}
          // Without a number there is no tolerance.
          onChange={(next) => onChange(next[unit] === undefined ? undefined : next)}
          disabled={disabled}
        />
      )}
    </div>
  );
}
