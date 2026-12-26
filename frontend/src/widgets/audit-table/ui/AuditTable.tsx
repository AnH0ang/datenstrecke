import type { AuditListOutput } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { moment } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

const TONES = { allowed: "success", denied: "warning", failed: "destructive" } as const;

export const AuditTable = ({ entries, showProject }: { entries: AuditListOutput[]; showProject?: boolean }) => (
  <Card className="overflow-hidden py-0">
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="pl-5">Time</TableHead>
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
          <TableRow key={entry.id}>
            <TableCell className="pl-5 whitespace-nowrap text-muted-foreground tabular-nums">
              {moment(entry.created_at)}
            </TableCell>
            <TableCell className="max-w-48 truncate">
              {entry.principal}
              {entry.token && <span className="block text-xs text-muted-foreground">with token {entry.token}</span>}
            </TableCell>
            <TableCell>
              {entry.operation.replaceAll("_", " ")}
              {entry.scope && <span className="block font-mono text-xs text-muted-foreground">{entry.scope}</span>}
            </TableCell>
            {showProject && <TableCell className="font-mono text-[13px]">{entry.project}</TableCell>}
            <TableCell className="font-mono text-[13px]">{entry.environment}</TableCell>
            <TableCell className="max-w-56 truncate font-mono text-xs" title={entry.target}>
              {entry.target}
            </TableCell>
            <TableCell>
              <StatusBadge tone={TONES[entry.outcome as keyof typeof TONES] ?? "neutral"}>{entry.outcome}</StatusBadge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
    {!entries.length && <p className="py-12 text-center text-sm text-muted-foreground">No entries</p>}
  </Card>
);
