import { plural, t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { cn } from "cn";

import type { Clustering, Version } from "@/shared/api";
import { count, metric, share } from "@/shared/lib/format";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { colorOf, traitName, traitShow, traitsOf } from "../model/clusters";
import { ClusterMark } from "./ClusterMark";
import { ClusterNames } from "./ClusterNames";

type Props = {
  node: string;
  version: Version;
  found: Clustering;
  picked: number | null;
  onPick: (place: number | null) => void;
};

/** Every cluster with its size and what sets it apart. A click singles one out in the pictures below. */
export function ClusterList({ node, version, found, picked, onPick }: Props) {
  const { clusters, traits } = found;
  const rows = clusters.reduce((sum, cluster) => sum + cluster.rows, 0);
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>{plural(clusters.length, { one: "# cluster", other: "# clusters" })}</CardTitle>
        <CardDescription>
          <Trans>
            Version {version.version} divides <Plural value={rows} one="# row" other="# rows" />, the largest cluster
            first. Click one to single it out below
          </Trans>
        </CardDescription>
        <CardAction>
          <ClusterNames node={node} clusters={clusters} />
        </CardAction>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">
              <Trans>Cluster</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Rows</Trans>
            </TableHead>
            <TableHead className="w-32" aria-label={t`Share of the rows`} />
            <TableHead className="text-right">
              <Trans>Silhouette</Trans>
            </TableHead>
            <TableHead className="pr-5">
              <Trans>What sets it apart</Trans>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {clusters.map((cluster, place) => {
            const on = picked === place;
            return (
              <TableRow
                key={cluster.name}
                className={cn("h-14 cursor-pointer", on && "on-main hover:bg-main")}
                onClick={() => onPick(on ? null : place)}
              >
                <TableCell className="pl-5">
                  <button type="button" aria-pressed={on} className="flex items-center gap-3 text-left font-bold">
                    <ClusterMark place={place} />
                    {cluster.name}
                  </button>
                </TableCell>
                <TableCell className="text-right tabular-nums">{count(cluster.rows)}</TableCell>
                <TableCell>
                  <span className="flex items-center gap-2">
                    <span className="h-3 w-16 shrink-0 overflow-hidden rounded-full border bg-secondary-background">
                      <span
                        className="block h-full"
                        style={{ background: colorOf(place), width: `${rows ? (cluster.rows / rows) * 100 : 0}%` }}
                      />
                    </span>
                    <span className="text-xs text-muted-foreground tabular-nums">{share(cluster.rows, rows)}</span>
                  </span>
                </TableCell>
                <TableCell className="text-right tabular-nums">{metric(cluster.silhouette)}</TableCell>
                <TableCell className="pr-5">
                  <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs">
                    {traitsOf(traits, place).map((trait) => (
                      <li key={traitName(trait)} className="whitespace-nowrap">
                        <span className="font-mono">{traitName(trait)}</span>{" "}
                        <span className="font-bold tabular-nums">{traitShow(trait, trait.inside[place])}</span>{" "}
                        <span className="text-muted-foreground tabular-nums">
                          <Trans>else {traitShow(trait, trait.outside[place])}</Trans>
                        </span>
                      </li>
                    ))}
                  </ul>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Card>
  );
}
