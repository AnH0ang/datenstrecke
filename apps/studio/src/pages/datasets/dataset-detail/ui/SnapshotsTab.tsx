import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { EyeIcon, GitCompareArrowsIcon, Table2Icon } from "lucide-react";
import { useState } from "react";

import type { Compared } from "@/entities/comparison";
import { useEnvironment } from "@/entities/environment";
import type { NodeGetOutput } from "@/shared/api";
import { EmptyState, StatusBadge } from "@/shared/kit";
import { bytes, count, moment } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ComparisonSheet } from "@/widgets/snapshot-comparison";

type Snapshot = NodeGetOutput["history"][number];
type Props = {
  data: NodeGetOutput;
  /** The fingerprint of the snapshot that the page shows. */
  opened: string;
  onOpen: (fingerprint: string) => void;
};

/** Every snapshot of this environment. One of a table can be opened, and compared with any other. */
export function SnapshotsTab({ data, opened, onOpen }: Props) {
  const { project, env } = useEnvironment();
  const [compared, setCompared] = useState<Compared | null>(null);
  const { history, state } = data;
  const current = state.snapshot?.fingerprint;
  if (!history.length) return <EmptyState icon={Table2Icon} title={t`No snapshots yet`} />;
  const sideOf = ({ fingerprint, rows, built_at }: Snapshot) => ({ fingerprint, environment: env, rows, built_at });
  /** An older one goes against the current one, and the current one against the one before it. */
  const compare = (index: number) => {
    const chosen = history[index]!;
    const other = history.find((item) => item.fingerprint === current && item !== chosen) ?? history[index + 1];
    const pair = [chosen, other ?? history[0]!].toSorted((a, b) => a.built_at.localeCompare(b.built_at));
    setCompared({ project, env, node: state.node, before: sideOf(pair[0]!), after: sideOf(pair[1]!) });
  };
  return (
    <div className="space-y-3">
      <Card className="overflow-hidden py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                <Trans>Fingerprint</Trans>
              </TableHead>
              <TableHead>
                <Trans>Built</Trans>
              </TableHead>
              <TableHead>
                <Trans>In</Trans>
              </TableHead>
              <TableHead className="text-right">
                <Trans>Rows</Trans>
              </TableHead>
              <TableHead className="text-right">
                <Trans>Size</Trans>
              </TableHead>
              <TableHead />
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {history.map((snapshot, index) => (
              <TableRow key={snapshot.fingerprint} className="h-14">
                <TableCell className="font-mono text-[0.8125rem]">{snapshot.fingerprint}</TableCell>
                <TableCell className="text-muted-foreground">{moment(snapshot.built_at)}</TableCell>
                <TableCell className="font-mono text-[0.8125rem]">{snapshot.environment}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {snapshot.rows === null ? "–" : count(snapshot.rows)}
                </TableCell>
                <TableCell className="text-right tabular-nums">{bytes(snapshot.size)}</TableCell>
                <TableCell className="text-right">
                  {snapshot.fingerprint === current && (
                    <StatusBadge tone="success">
                      <Trans>Current</Trans>
                    </StatusBadge>
                  )}
                  {snapshot.fingerprint === opened && opened !== current && (
                    <StatusBadge tone="info">
                      <Trans>Open</Trans>
                    </StatusBadge>
                  )}
                </TableCell>
                <TableCell className="text-right whitespace-nowrap">
                  {snapshot.kind === "table" && (
                    <>
                      <Button
                        size="xs"
                        variant="ghost"
                        disabled={snapshot.fingerprint === opened}
                        onClick={() => onOpen(snapshot.fingerprint)}
                      >
                        <EyeIcon /> <Trans>Open</Trans>
                      </Button>
                      <Button size="xs" variant="ghost" disabled={history.length < 2} onClick={() => compare(index)}>
                        <GitCompareArrowsIcon /> <Trans>Compare</Trans>
                      </Button>
                    </>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      {state.kind === "table" && history.length > 1 && (
        <p className="text-sm text-muted-foreground">
          <Trans>
            To go back to an older snapshot, revert the change in the flow. The next build then takes it again, as long
            as its sources are the same.
          </Trans>
        </p>
      )}
      <ComparisonSheet
        compared={compared}
        onClose={() => setCompared(null)}
        choices={{
          sides: history.map(sideOf),
          onChange: (before, after) => setCompared((open) => open && { ...open, before, after }),
        }}
      />
    </div>
  );
}
