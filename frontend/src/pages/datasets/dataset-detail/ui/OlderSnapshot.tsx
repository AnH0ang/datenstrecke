import { useQuery } from "@tanstack/react-query";
import { HistoryIcon, Trash2Icon } from "lucide-react";
import type { ReactNode } from "react";

import { useEnvironment } from "@/entities/environment";
import { isMissing, snapshotGetOptions, type SnapshotGetOutput } from "@/shared/api";
import { EmptyState, Loaded, Name } from "@/shared/kit";
import { moment, shortHash } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";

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
        title="This snapshot is gone"
        action={<Button onClick={onClose}>Show the current one</Button>}
      >
        <Name>{fingerprint}</Name> was deleted, or it belongs to another environment. Old snapshots are only kept for a
        while.
      </EmptyState>
    );
  return <Loaded query={found}>{children}</Loaded>;
}

/** Says that the page does not show what everybody else reads. */
export const OlderNote = ({ snapshot, onClose }: { snapshot: SnapshotGetOutput; onClose: () => void }) => (
  <Alert>
    <HistoryIcon />
    <AlertTitle>You see the snapshot of {moment(snapshot.built_at)}</AlertTitle>
    <AlertDescription>
      <span>
        It was built in <Name>{snapshot.environment}</Name>
        {snapshot.commit && (
          <>
            {" "}
            from the commit <Name>{shortHash(snapshot.commit)}</Name>
          </>
        )}
        . What reads this dataset reads the current one.
      </span>
      <Button size="sm" variant="outline" className="mt-2" onClick={onClose}>
        Show the current one
      </Button>
    </AlertDescription>
  </Alert>
);
