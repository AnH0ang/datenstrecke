import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PencilIcon } from "lucide-react";
import { useState } from "react";

import { AgeBadge, TagLinks, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import type { NodeState } from "@/shared/api";
import { ActionButton, Facts } from "@/shared/kit";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

import { InsteadLink } from "./InsteadLink";
import { LabelsForm } from "./LabelsForm";

export type Labels = Pick<NodeState, "node" | "kind" | "owner" | "tags" | "trust" | "instead" | "max_age" | "outdated">;

/** Who answers for a dataset, how it is found, whether others should build on it, and how old it may get. */
export function LabelsCard({ state }: { state: Labels }) {
  const { project, env, locked } = useEnvironment();
  const [editing, setEditing] = useState(false);
  const empty = !state.owner && !state.tags.length && !state.trust && !state.max_age;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Owner and tags</Trans>
        </CardTitle>
        {!editing && (
          <CardAction>
            <ActionButton size="sm" variant="outline" blocked={locked} onClick={() => setEditing(true)}>
              <PencilIcon /> {empty ? t`Add` : t`Edit`}
            </ActionButton>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="px-5">
        {editing ? (
          <LabelsForm state={state} onClose={() => setEditing(false)} />
        ) : empty ? (
          <p className="text-sm text-muted-foreground">
            <Trans>Nothing yet. Say who answers for it, so that others know whom to ask.</Trans>
          </p>
        ) : (
          <Facts
            items={{
              ...(state.owner ? { [t`Owner`]: state.owner } : {}),
              ...(state.trust ? { [t`Label`]: <TrustBadge trust={state.trust} /> } : {}),
              ...(state.instead
                ? {
                    [t`Use instead`]: <InsteadLink kind={state.kind} instead={state.instead} />,
                  }
                : {}),
              ...(state.max_age
                ? {
                    [t`Highest age`]: (
                      <span className="flex items-center gap-2">
                        {state.max_age} <AgeBadge state={state} />
                      </span>
                    ),
                  }
                : {}),
              ...(state.tags.length ? { [t`Tags`]: <TagLinks project={project} env={env} tags={state.tags} /> } : {}),
            }}
          />
        )}
      </CardContent>
    </Card>
  );
}
