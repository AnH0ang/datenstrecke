import { t } from "@lingui/core/macro";

import type { Value } from "@/entities/flow";

import { TextInput, valueShow } from "./inputs";

const KINDS = [
  ["true_positive", t`Found`],
  ["false_positive", t`False alarm`],
  ["false_negative", t`Missed`],
  ["true_negative", t`Rightly left alone`],
] as const;

type Props = { value: unknown; set: (value: unknown) => void; disabled?: boolean | undefined };

/** What one prediction of each kind brings in. Values of 0 are left out of the file. */
export function ProfitField({ value, set, disabled }: Props) {
  const inner = (value ?? {}) as Value;
  return (
    <div className="grid grid-cols-2 gap-3">
      {KINDS.map(([name, label]) => (
        <label key={name} className="space-y-1 text-xs text-muted-foreground">
          {label}
          <TextInput
            type="number"
            value={valueShow(inner[name])}
            placeholder="0"
            onCommit={(next) => {
              const { [name]: _, ...rest } = inner;
              const changed = Number(next) ? { ...inner, [name]: Number(next) } : rest;
              set(Object.keys(changed).length ? changed : undefined);
            }}
            disabled={disabled}
          />
        </label>
      ))}
    </div>
  );
}
