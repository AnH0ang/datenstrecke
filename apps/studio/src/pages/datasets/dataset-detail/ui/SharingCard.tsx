import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import type { NodeGetOutput } from "@/shared/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

type Props = Pick<NodeGetOutput, "readers"> & { state: Pick<NodeGetOutput["state"], "shared_with"> };

/** Which other projects may read a dataset, and which ones do. */
export function SharingCard({ state: { shared_with: shared }, readers }: Props) {
  if (!shared.length) return null;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Shared</Trans>
        </CardTitle>
        <CardDescription>
          {shared.includes("*")
            ? t`Every project on this server may read what prod holds.`
            : t`These projects may read what prod holds: ${shared.join(", ")}`}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5 text-sm">
        {readers.length ? (
          <>
            <p>
              <Trans>These datasets read it. A column that goes away needs the approval of a second person.</Trans>
            </p>
            <ul className="mt-2 divide-y divide-border/20">
              {readers.map(({ project, name }) => (
                <li key={`${project}/${name}`} className="truncate py-1.5 font-mono text-[0.8125rem]">
                  {project}/{name}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-muted-foreground">
            <Trans>No project reads it yet.</Trans>
          </p>
        )}
      </CardContent>
    </Card>
  );
}
