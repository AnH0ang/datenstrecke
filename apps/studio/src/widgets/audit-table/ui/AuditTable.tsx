import { Card } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import type { AuditListOutput } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { moment } from "@/shared/lib/format";
import { capital } from "@/shared/lib/text";

const TONES = { allowed: "success", denied: "warning", failed: "destructive" } as const;
const NONE = <span className="font-sans text-sm text-muted-foreground">–</span>;

export const AuditTable = ({ entries, showProject }: { entries: AuditListOutput[]; showProject?: boolean }) => (
  <Card className="overflow-hidden py-0">
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Time</TableHead>
          <TableHead>Who</TableHead>
          <TableHead>What</TableHead>
          {showProject && <TableHead>Project</TableHead>}
          <TableHead>Environment</TableHead>
          <TableHead>Target</TableHead>
          <TableHead>Outcome</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {entries.map((entry) => (
          <TableRow key={entry.id} className="h-14">
            <TableCell className="whitespace-nowrap text-muted-foreground tabular-nums">
              {moment(entry.created_at)}
            </TableCell>
            <TableCell className="max-w-48 truncate">
              {entry.principal}
              {entry.token && <span className="block text-xs text-muted-foreground">with token {entry.token}</span>}
            </TableCell>
            <TableCell>
              {capital(entry.operation.replaceAll("_", " "))}
              {entry.scope && <span className="block font-mono text-xs text-muted-foreground">{entry.scope}</span>}
            </TableCell>
            {showProject && <TableCell className="font-mono text-[13px]">{entry.project || NONE}</TableCell>}
            <TableCell className="font-mono text-[13px]">{entry.environment || NONE}</TableCell>
            <TableCell className="max-w-56 truncate font-mono text-xs" title={entry.target}>
              {entry.target || NONE}
            </TableCell>
            <TableCell>
              <StatusBadge tone={TONES[entry.outcome as keyof typeof TONES] ?? "neutral"}>
                {capital(entry.outcome)}
              </StatusBadge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
    {!entries.length && <p className="py-12 text-center text-sm text-muted-foreground">No entries</p>}
  </Card>
);
