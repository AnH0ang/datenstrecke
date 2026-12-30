import { t } from "@lingui/core/macro";

import { brief, fixed } from "@/shared/lib/format";

import { short, signed } from "../model/report";

export type Reason = { feature: string; value: string | null; effect: number };

type Props = {
  reasons: Reason[];
  /** Effects on a probability are shown in points of a hundred. */
  chance: boolean;
};

/** What pushed a prediction up or down, the strongest first. */
export function Reasons({ reasons, chance }: Props) {
  const most = Math.max(...reasons.map((reason) => Math.abs(reason.effect)), 1e-9);
  return (
    <ul className="space-y-1.5">
      {reasons.map(({ feature, value, effect }) => (
        <li key={feature} className="grid grid-cols-[minmax(0,1fr)_7rem_3.5rem] items-center gap-3 text-xs">
          <span className="truncate" title={value === null ? t`${feature} is empty` : t`${feature} is ${value}`}>
            <span className="font-mono">{feature}</span>{" "}
            <span className="text-muted-foreground">{value === null ? t`is empty` : `= ${brief(value)}`}</span>
          </span>
          <span className="relative h-3.5" aria-hidden>
            <span className="absolute inset-y-0 left-1/2 w-px bg-foreground" />
            <span
              className="absolute inset-y-0 rounded-xs border"
              style={{
                width: `${(Math.abs(effect) / most) * 50}%`,
                [effect < 0 ? "right" : "left"]: "50%",
                background: effect < 0 ? "var(--chart-2)" : "var(--chart-1)",
              }}
            />
          </span>
          <span className="text-right tabular-nums">
            {signed(effect, (size) => (chance ? fixed(size * 100, 1) : short(size)))}
          </span>
        </li>
      ))}
    </ul>
  );
}
