import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { HistoryIcon, Trash2Icon } from "lucide-react";
import type { ReactNode } from "react";

import { useEnvironment } from "@/entities/environment";
import { isMissing, snapshotGetOptions, type SnapshotGetOutput } from "@/shared/api";
import { EmptyState, Loaded, Name } from "@/shared/kit";
import { moment, shortHash } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";

type Props = {
  node: string;
  fingerprint: string;
  onClose: () => void;
  children: (snapshot: SnapshotGetOutput) => ReactNode;
};

/** Reads an older snapshot for the page. It can be deleted while a link to it still exists. */
export function OlderSnapshot({ node, fingerprint, onClose, children }: Props) {
  const { path, query } = useEnvironment();
  const found = useQuery({
    ...snapshotGetOptions({ path: { ...path, node, fingerprint }, query }),
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (isMissing(found.error))
    return (
      <EmptyState
        icon={Trash2Icon}
        title={t`This snapshot is gone`}
        action={
          <Button onClick={onClose}>
            <Trans>Show the current one</Trans>
          </Button>
        }
      >
        <Trans>
          <Name>{fingerprint}</Name> was deleted, or it belongs to another environment. Old snapshots are only kept for
          a while.
        </Trans>
      </EmptyState>
    );
  return <Loaded query={found}>{children}</Loaded>;
}

/** Says that the page does not show what everybody else reads. */
export const OlderNote = ({ snapshot, onClose }: { snapshot: SnapshotGetOutput; onClose: () => void }) => (
  <Alert>
    <HistoryIcon />
    <AlertTitle>
      <Trans>You see the snapshot of {moment(snapshot.built_at)}</Trans>
    </AlertTitle>
    <AlertDescription>
      <span>
        {snapshot.commit ? (
          <Trans>
            It was built in <Name>{snapshot.environment}</Name> from the commit{" "}
            <Name>{shortHash(snapshot.commit)}</Name>.
          </Trans>
        ) : (
          <Trans>
            It was built in <Name>{snapshot.environment}</Name>.
          </Trans>
        )}{" "}
        <Trans>What reads this dataset reads the current one.</Trans>
      </span>
      <Button size="sm" variant="outline" className="mt-2" onClick={onClose}>
        <Trans>Show the current one</Trans>
      </Button>
    </AlertDescription>
  </Alert>
);
