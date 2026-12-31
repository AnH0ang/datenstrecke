import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import { count, metric } from "@/shared/lib/format";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { type Grouping, type Report, signed } from "../model/report";
import { Plot } from "./Plot";

/** The metrics of each group beside those of all rows. */
export function Groups({ item, report, metrics }: { item: Grouping; report: Report; metrics: Record<string, number> }) {
  const known = Object.keys(metrics).filter((name) => item.groups.some((group) => name in group.metrics));
  // A function of the project measures all rows only.
  const main = known.includes(report.metric) ? report.metric : (known[0] ?? "");
  const others = known.filter((name) => name !== main);
  const shown = [main, ...others.slice(0, 4)];
  const whole = metrics[main] ?? 0;
  return (
    <Plot
      title={
        <Trans>
          By <span className="font-mono text-[0.93em]">{item.column}</span>
        </Trans>
      }
      hint={t`The metrics of each group. Over all rows, ${main} is ${metric(whole)}`}
    >
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="font-mono text-[0.8125rem]">{item.column}</TableHead>
            <TableHead className="text-right">
              <Trans>Rows</Trans>
            </TableHead>
            {shown.map((name) => (
              <TableHead key={name} className="text-right font-mono text-[0.8125rem]">
                {name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {item.groups.map((group) => {
            const value = group.metrics[main];
            const change = value === undefined ? 0 : value - whole;
            const worse = report.minimized.includes(main) ? change > 0 : change < 0;
            return (
              <TableRow key={group.value}>
                <TableCell className="max-w-56 truncate font-mono text-[0.8125rem]" title={group.value}>
                  {group.value}
                </TableCell>
                <TableCell className="text-right tabular-nums">{count(group.rows)}</TableCell>
                {shown.map((name) => (
                  <TableCell key={name} className="text-right tabular-nums">
                    {metric(group.metrics[name])}
                    {name === main && value !== undefined && (
                      <span
                        className={cn(
                          "ml-2 inline-block w-14 text-xs",
                          worse && Math.abs(change) >= 0.05 * Math.abs(whole)
                            ? "text-destructive-ink"
                            : "text-muted-foreground",
                        )}
                      >
                        {signed(change, metric)}
                      </span>
                    )}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Plot>
  );
}
