import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { useState } from "react";

import type { Cluster, Trait } from "@/shared/api";
import { Hint } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { apartTell, strengthOf, traitName, traitShow } from "../model/clusters";
import { ClusterMark } from "./ClusterMark";

type Props = { clusters: Cluster[]; traits: Trait[]; picked: number | null };

/** As many traits as are read at once. They are sorted, so the ones behind them say less. */
const FIRST = 12;

const tint = (apart: number) =>
  `color-mix(in oklab, var(${apart < 0 ? "--chart-2" : "--chart-1"}) ${Math.round(strengthOf(apart) * 55)}%, var(--card))`;

/** What is usual in each cluster. A cell has more colour the further it lies from the other clusters. */
export function ClusterProfile({ clusters, traits, picked }: Props) {
  const [all, setAll] = useState(false);
  const shown = all ? traits : traits.slice(0, FIRST);
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-1 text-center text-sm">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 bg-card" aria-label={t`Feature`} />
              {clusters.map((cluster, place) => (
                <th
                  key={cluster.name}
                  className={cn(
                    "min-w-20 px-1 pb-1 align-bottom text-xs font-bold transition-opacity",
                    picked !== null && picked !== place && "opacity-35",
                  )}
                >
                  <span className="flex flex-col items-center gap-1">
                    {cluster.name}
                    <ClusterMark place={place} />
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((trait) => (
              <tr key={traitName(trait)}>
                <th
                  className="sticky left-0 z-10 max-w-32 truncate bg-card pr-2 text-left font-mono text-xs font-normal sm:max-w-64"
                  title={traitName(trait)}
                >
                  {traitName(trait)}
                </th>
                {clusters.map((cluster, place) => (
                  <td
                    key={cluster.name}
                    aria-label={apartTell(trait, place, cluster.name)}
                    className={cn("p-0 transition-opacity", picked !== null && picked !== place && "opacity-35")}
                  >
                    <Hint text={apartTell(trait, place, cluster.name)}>
                      <span
                        className="flex h-9 items-center justify-center rounded-md border px-2 whitespace-nowrap tabular-nums"
                        style={{ background: tint(trait.apart[place] ?? 0) }}
                      >
                        {traitShow(trait, trait.inside[place])}
                      </span>
                    </Hint>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
        <span className="flex items-center gap-2">
          <Trans>
            less than the others
            <span
              className="h-3 w-32 rounded-full border"
              style={{ background: `linear-gradient(to right, ${tint(-2)}, var(--card), ${tint(2)})` }}
            />
            more
          </Trans>
        </span>
        {traits.length > FIRST && (
          <Button size="sm" variant="outline" onClick={() => setAll(!all)}>
            {all ? t`Show the strongest` : t`Show all ${traits.length}`}
          </Button>
        )}
      </div>
    </div>
  );
}
