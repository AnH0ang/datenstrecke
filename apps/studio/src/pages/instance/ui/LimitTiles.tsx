import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import type { OrganizationGetOutput } from "@/shared/api";
import { count, fixed } from "@/shared/lib/format";
import { Card } from "@datenstrecke/ui/components/card";
import { Progress } from "@datenstrecke/ui/components/progress";

type Props = Pick<OrganizationGetOutput, "limits" | "used">;

/** What is used of what an organization may have. Without a limit, it is only the number. */
export function LimitTiles({ limits, used }: Props) {
  const tiles = [
    { title: t`Projects`, used: count(used.projects), limit: limits.projects, part: used.projects },
    {
      title: t`Compute hours this month`,
      used: fixed(used.compute_hours, 1),
      limit: limits.compute_hours,
      part: used.compute_hours,
    },
    { title: t`Storage in GB`, used: fixed(used.storage_gb, 2), limit: limits.storage_gb, part: used.storage_gb },
    {
      title: t`Provided tokens this month`,
      used: count(used.model_tokens),
      limit: limits.model_tokens,
      part: used.model_tokens,
    },
  ];
  const each = [
    limits.steps !== null && t`${limits.steps} steps at once`,
    limits.notebooks !== null && t`${limits.notebooks} notebooks at once`,
    limits.memory_gb !== null && t`${count(limits.memory_gb)} GB of memory for a step`,
    limits.cpus !== null && t`${limits.cpus} processors for a step`,
    limits.step_minutes !== null && t`${limits.step_minutes} minutes for a step`,
  ].filter(Boolean);
  return (
    <div className="space-y-3">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map((tile) => (
          <Card key={tile.title} className="gap-2 px-5 py-4">
            <p className="text-sm text-muted-foreground">{tile.title}</p>
            <p className="text-lg font-bold tabular-nums">
              {tile.used}
              {tile.limit !== null && (
                <span className="text-sm font-normal text-muted-foreground">
                  {" "}
                  <Trans>of {count(tile.limit)}</Trans>
                </span>
              )}
            </p>
            {tile.limit !== null && (
              <Progress
                value={tile.limit ? Math.min(100, (100 * tile.part) / tile.limit) : 100}
                aria-label={tile.title}
              />
            )}
          </Card>
        ))}
      </div>
      {each.length > 0 && <p className="text-sm text-muted-foreground">{each.join(" · ")}</p>}
    </div>
  );
}
