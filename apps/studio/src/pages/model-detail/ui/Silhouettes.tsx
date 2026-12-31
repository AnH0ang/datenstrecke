import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import type { Cluster } from "@/shared/api";
import { metric } from "@/shared/lib/format";

import { colorOf, silhouetteShape } from "../model/clusters";
import { ClusterMark } from "./ClusterMark";

type Props = { clusters: Cluster[]; average: number; picked: number | null };

/** A shape for each cluster: its rows from the best one at the top to the worst one. A wide shape is a good cluster. */
export function Silhouettes({ clusters, average, picked }: Props) {
  // In tenths, so that the axis ends on a round number.
  const lowest = Math.min(0, ...clusters.flatMap((cluster) => cluster.silhouettes));
  const [low, high] = [Math.floor(lowest * 10) / 10, 1];
  const at = (value: number) => `${((value - low) / (high - low)) * 100}%`;
  const line = (value: number, className: string) => (
    <span className={cn("absolute inset-y-0 w-px", className)} style={{ left: at(value) }} />
  );
  return (
    <div className="space-y-2 text-xs">
      <ul className="max-h-72 space-y-1 overflow-y-auto">
        {clusters.map((cluster, place) => (
          <li
            key={cluster.name}
            className={cn(
              "grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)_3rem] sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)_3rem] items-center gap-3 transition-opacity",
              picked !== null && picked !== place && "opacity-35",
            )}
          >
            <span className="flex min-w-0 items-center gap-2" title={cluster.name}>
              <ClusterMark place={place} />
              <span className="truncate">{cluster.name}</span>
            </span>
            <span className="relative h-10" role="img" aria-label={`${cluster.name}: ${metric(cluster.silhouette)}`}>
              <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full" aria-hidden>
                <polygon points={silhouetteShape(cluster.silhouettes, low, high)} fill={colorOf(place)} />
              </svg>
              {line(0, "bg-foreground")}
              {line(average, "border-l border-dashed border-foreground/60")}
            </span>
            <span className="text-right font-bold tabular-nums">{metric(cluster.silhouette)}</span>
          </li>
        ))}
      </ul>
      <div className="grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)_3rem] sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)_3rem] gap-3 text-muted-foreground tabular-nums">
        <span />
        <span className="relative h-4">
          {[...(low < -0.15 ? [low] : []), 0, 0.5, 1].map((value) => (
            <span
              key={value}
              className={cn(
                "absolute -translate-x-1/2 last:-translate-x-full",
                // A phone has no room for it beside the zero.
                value < 0 && "hidden translate-x-0 sm:block",
              )}
              style={{ left: at(value) }}
            >
              {value}
            </span>
          ))}
        </span>
        <span />
      </div>
      <p className="text-muted-foreground">
        <Trans>The dashed line is the average over all rows, {metric(average)}</Trans>
      </p>
    </div>
  );
}
