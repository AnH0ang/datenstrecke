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
        <span>Rows that may break it</span>
        <Choice
          className="h-8 min-w-0 flex-1"
          label="Rows that may break it"
          value={unit}
          options={[
            { value: "none", label: "none" },
            { value: "share", label: "a share" },
            { value: "rows", label: "a number" },
          ]}
          onChange={(next) => onChange(next === "none" ? undefined : next === "share" ? { share: 0.01 } : { rows: 10 })}
          disabled={disabled}
        />
      </div>
      {value && (
        <LimitInput
          value={value}
          field={unit}
          word="above"
          unit={unit === "share" ? "0.01 is 1%" : "rows"}
          warns={warns && !("warn" in value)}
          // Without a number there is no tolerance.
          onChange={(next) => onChange(next[unit] === undefined ? undefined : next)}
          disabled={disabled}
        />
      )}
    </div>
  );
}
