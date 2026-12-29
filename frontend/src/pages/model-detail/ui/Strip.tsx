import { t } from "@lingui/core/macro";
import { cn } from "cn";

import { metric } from "@/shared/lib/format";

type Props = {
  /** The value of each fold. */
  values: number[];
  mean: number;
  /** The scale that several strips share, so that they can be compared. */
  low: number;
  high: number;
  strong?: boolean;
};

/** A line from the lowest to the highest fold, with a dot per fold and a bar at the mean. */
export function Strip({ values, mean, low, high, strong }: Props) {
  const width = high - low || 1;
  const at = (value: number) => `${((value - low) / width) * 100}%`;
  const [least, most] = [Math.min(...values, mean), Math.max(...values, mean)];
  return (
    <span
      role="img"
      aria-label={
        values.length > 1
          ? t`${metric(mean)} on average, from ${metric(least)} to ${metric(most)}`
          : t`${metric(mean)} on one part of the rows`
      }
      className="relative block h-5 w-full min-w-24"
    >
      <span className="absolute inset-x-0 top-1/2 h-px bg-muted-foreground/30" />
      {values.length > 1 && (
        <span
          className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-chart-2/60"
          style={{ left: at(least), width: `${((most - least) / width) * 100}%` }}
        />
      )}
      {values.length > 1 &&
        values.map((value, index) => (
          <span
            key={index}
            title={t`Fold ${index + 1}: ${metric(value)}`}
            className="absolute top-1/2 size-2 -translate-1/2 rounded-full bg-chart-2/60 ring-1 ring-card"
            style={{ left: at(value) }}
          />
        ))}
      <span
        className={cn(
          "absolute top-1/2 h-4 w-1.5 -translate-1/2 rounded-full bg-chart-2 ring-2 ring-card",
          strong && "h-5",
        )}
        style={{ left: at(mean) }}
      />
    </span>
  );
}

/** The scale of several strips, with a little room at both ends. */
export function scaleOf(values: number[]): { low: number; high: number } {
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const room = (high - low) * 0.06 || 0.05;
  return { low: low - room, high: high + room };
}
