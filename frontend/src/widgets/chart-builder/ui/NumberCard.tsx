import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ArrowDownIcon, ArrowRightIcon, ArrowUpIcon } from "lucide-react";

import { figure, share } from "@/shared/lib/format";

import type { Trend } from "../model/shape";
import type { Reference } from "../model/spec";

/** One number, large enough to be read from afar, and what it is compared with. */
export function NumberCard({ trend, goal }: { trend: Trend; goal?: Reference | undefined }) {
  const { value, period, change, before, values } = trend;
  const Arrow = change === null || change === 0 ? ArrowRightIcon : change > 0 ? ArrowUpIcon : ArrowDownIcon;
  return (
    <div className="flex h-full min-h-0 flex-col gap-1">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-4xl font-extrabold tracking-tight">{value === null ? "–" : figure(value)}</span>
        <span className="text-xs text-muted-foreground empty:hidden">{period}</span>
      </p>
      {change !== null && (
        <p className="flex items-center gap-x-1.5 text-xs whitespace-nowrap text-muted-foreground">
          {/* Nobody but the reader knows whether more is better, so it has no color. */}
          <span className="flex items-center gap-0.5 font-bold text-foreground">
            <Arrow
              className="size-3.5"
              aria-label={change > 0 ? t({ message: "Up", context: "trend" }) : change < 0 ? t`Down` : t`Unchanged`}
            />
            {share(Math.abs(change), 1)}
          </span>
          {/* The value of the period before. */}
          <Trans>from {before}</Trans>
        </p>
      )}
      {goal && value !== null && <Goal goal={goal} value={value} />}
      {values.length > 1 && <Line values={values} />}
    </div>
  );
}

function Goal({ goal, value }: { goal: Reference; value: number }) {
  const part = goal.value > 0 ? value / goal.value : null;
  return (
    <div className="space-y-1 text-xs text-muted-foreground">
      <p>
        {goal.label || t`Goal`}: {figure(goal.value)}
        {part !== null && ` · ${share(Math.max(part, 0), 1)}`}
      </p>
      {part !== null && (
        <div className="h-1.5 overflow-hidden rounded-full bg-muted print:[print-color-adjust:exact]">
          <div className="h-full bg-chart-1" style={{ width: `${Math.min(Math.max(part, 0), 1) * 100}%` }} />
        </div>
      )}
    </div>
  );
}

const [WIDE, HIGH] = [100, 32];

/** The way to the number, without an axis. A period without a value is left out. */
function Line({ values }: { values: (number | null)[] }) {
  const known = values.filter((value) => value !== null);
  const [low, high] = [Math.min(...known), Math.max(...known)];
  const points = values.flatMap((value, index) => {
    const part = value === null ? null : high > low ? (value - low) / (high - low) : 0.5;
    return part === null ? [] : [`${(index / (values.length - 1)) * WIDE},${HIGH - 2 - part * (HIGH - 4)}`];
  });
  return (
    <svg
      viewBox={`0 0 ${WIDE} ${HIGH}`}
      preserveAspectRatio="none"
      aria-hidden="true"
      className="mt-1 max-h-40 min-h-6 w-full flex-1 @max-2xl:h-10 @max-2xl:flex-none"
    >
      <polyline
        points={points.join(" ")}
        fill="none"
        stroke="var(--chart-1)"
        strokeWidth={2}
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
