import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { organizationUsageGetOptions } from "@/shared/api";
import { Loaded } from "@/shared/kit";
import { bytes, count, dated, duration } from "@/shared/lib/format";
import { Card } from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

/** The current month and the eleven before it, in UTC as the server counts them. */
function months(): { value: string; label: string }[] {
  const now = new Date();
  return Array.from({ length: 12 }, (_, back) => {
    const year = now.getUTCFullYear();
    const month = now.getUTCMonth() - back;
    // Noon in the middle of the month is in the same month in every time zone.
    const time = new Date(Date.UTC(year, month, 15, 12));
    return { value: time.toISOString().slice(0, 7), label: dated(time, "MMMM yyyy") };
  });
}

export function UsageSection({ organization }: { organization: string }) {
  const choices = months();
  const [month, setMonth] = useState(choices[0]?.value ?? "");
  const usage = useQuery({
    ...organizationUsageGetOptions({ path: { organization }, query: { month } }),
    placeholderData: keepPreviousData,
  });
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-extrabold tracking-tight">
          <Trans>Usage</Trans>
        </h2>
        <Select value={month} onValueChange={setMonth}>
          <SelectTrigger aria-label={t`Month`} className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {choices.map(({ value, label }) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Loaded query={usage}>
        {({ projects }) =>
          projects.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      <Trans>Project</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Builds</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Previews and checks</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Notebooks</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Tokens</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Storage</Trans>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {projects.map((row) => (
                    <TableRow key={row.project}>
                      <TableCell className="font-mono text-[0.8125rem]">{row.project}</TableCell>
                      <TableCell className="text-right tabular-nums">{duration(row.step_seconds)}</TableCell>
                      <TableCell className="text-right tabular-nums">{duration(row.task_seconds)}</TableCell>
                      <TableCell className="text-right tabular-nums">{duration(row.notebook_seconds)}</TableCell>
                      <TableCell className="text-right tabular-nums">{count(row.tokens)}</TableCell>
                      <TableCell className="text-right tabular-nums">{bytes(row.stored)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <p className="py-6 text-sm text-muted-foreground">
              <Trans>Nothing was used in this month.</Trans>
            </p>
          )
        }
      </Loaded>
    </section>
  );
}
