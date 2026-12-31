import { cn } from "cn";

import { colorOf } from "../model/clusters";

/** The number of a cluster on its colour, which is the same in every picture. */
export const ClusterMark = ({ place, className }: { place: number; className?: string }) => (
  <span
    className={cn(
      "inline-flex size-6 shrink-0 items-center justify-center rounded-full border bg-secondary-background text-xs font-bold tabular-nums",
      className,
    )}
    style={{ boxShadow: `inset 0 0 0 3px ${colorOf(place)}` }}
    aria-hidden
  >
    {place + 1}
  </span>
);
