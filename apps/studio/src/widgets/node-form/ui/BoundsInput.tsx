import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { Fragment } from "react";

import type { Value } from "@/entities/flow";

import { type Common, TextInput, valueShow } from "./inputs";
import { amount, cleaned, Verdict } from "./LimitInput";

const SIDES: Record<string, string> = { min: t`at least`, max: t`at most` };

/** A check with bounds on both sides: outside of the first row it fails, and outside of the second it warns. */
export function BoundsInput({
  value,
  onChange,
  sides = SIDES,
  placeholder = "",
  warns,
  disabled,
}: Common & {
  value: Value;
  onChange: (value: Value) => void;
  /** The fields with their names. */
  sides?: Record<string, string>;
  placeholder?: string;
  /** The check only warns, so one row is enough. */
  warns: boolean;
}) {
  const warnSet = (next: Value) => {
    const { warn: _, ...rest } = value;
    const left = cleaned(next);
    onChange(Object.keys(left).length ? { ...rest, warn: left } : rest);
  };
  const narrow = Object.keys(sides).length > 2;
  const rows = [
    { isWarning: warns, bounds: value, set: (next: Value) => onChange(cleaned(next)), hint: placeholder },
    ...(warns
      ? []
      : [{ isWarning: true, bounds: (value.warn ?? {}) as Value, set: warnSet, hint: narrow ? "–" : t`optional` }]),
  ];
  return (
    <div
      className={cn(
        "grid items-center gap-x-2 gap-y-1.5 text-sm",
        narrow ? "grid-cols-[auto_1fr_1fr_1fr]" : "grid-cols-[auto_1fr_1fr]",
      )}
    >
      <span />
      {Object.entries(sides).map(([side, name]) => (
        <span key={side} className="text-xs text-muted-foreground">
          {name}
        </span>
      ))}
      {rows.map(({ isWarning, bounds, set, hint }) => {
        const title = isWarning ? t`Warns unless` : t`Fails unless`;
        return (
          <Fragment key={title}>
            <Verdict warns={isWarning}>{title}</Verdict>
            {Object.entries(sides).map(([side, name]) => (
              <TextInput
                key={side}
                type="number"
                value={valueShow(bounds[side])}
                onCommit={(next) => set({ ...bounds, [side]: amount(next) })}
                placeholder={hint}
                aria-label={`${title} ${name}`}
                disabled={disabled}
              />
            ))}
          </Fragment>
        );
      })}
    </div>
  );
}
