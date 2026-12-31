import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import { count, fixed, percent } from "@/shared/lib/format";
import { StatusBadge } from "@/shared/kit";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { type Comparison, type Treatment } from "../model/report";
import { Plot } from "./Plot";

/** Under this ratio, a difference between groups is usually looked into: the four-fifths rule. */
const FAIR = 0.8;
const FEWEST = 20;

const MEASURES: Record<string, { title: string; hint: string }> = {
  demographic_parity: { title: t`Demographic parity`, hint: t`Every group gets the outcome as often` },
  equal_opportunity: { title: t`Equal opportunity`, hint: t`Who should get it, gets it as often` },
  equalized_odds: { title: t`Equalized odds`, hint: t`Right and wrong as often in every group` },
  predictive_parity: { title: t`Predictive parity`, hint: t`The outcome is deserved as often` },
};

const RATES: [keyof Treatment & ("selected" | "found" | "alarmed" | "right"), string, string][] = [
  ["selected", t`Gets it`, t`The share of the group that gets the outcome`],
  ["found", t`Rightly`, t`Of those that should get it, the share that does`],
  ["alarmed", t`Wrongly`, t`Of those that should not get it, the share that does`],
  ["right", t`Deserved`, t`Of those that get it, the share that should`],
];

/** Whether the groups of a column are treated alike. */
export const Fairness = ({ item }: { item: Comparison }) => (
  <Plot
    title={
      <Trans>
        Fairness by <span className="font-mono text-[0.93em]">{item.column}</span>
      </Trans>
    }
    hint={
      <Trans>
        Who is predicted as <span className="font-mono text-[0.93em]">{item.outcome}</span>. Each measure divides the
        lowest rate of a group by the highest, so 1 is equal treatment
      </Trans>
    }
  >
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Object.entries(MEASURES).map(([name, { title, hint }]) => {
          const value = item.measures[name];
          if (value === undefined) return null;
          return (
            <div key={name} className="space-y-2">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-bold">{title}</span>
                <span className="text-lg font-extrabold tabular-nums">{fixed(value, 2)}</span>
              </div>
              <div className="relative h-3 overflow-hidden rounded-full border bg-secondary-background">
                <div
                  className={cn("h-full border-r", value >= FAIR ? "bg-success" : "bg-warning")}
                  style={{ width: `${value * 100}%` }}
                />
                <div className="absolute inset-y-0 w-0.5 bg-foreground" style={{ left: `${FAIR * 100}%` }} />
              </div>
              <div className="flex items-start justify-between gap-2 text-xs text-muted-foreground">
                {hint}
                <StatusBadge tone={value >= FAIR ? "success" : "warning"}>
                  {value >= FAIR ? t`Alike` : t`Look closer`}
                </StatusBadge>
              </div>
            </div>
          );
        })}
      </div>
      {Object.keys(item.measures).length === 0 && (
        <p className="text-sm text-muted-foreground">
          <Trans>Fewer than two groups have {FEWEST} rows, so none are compared.</Trans>
        </p>
      )}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="font-mono text-[0.8125rem]">{item.column}</TableHead>
            <TableHead className="text-right">
              <Trans>Rows</Trans>
            </TableHead>
            {RATES.map(([name, title, hint]) => (
              <TableHead key={name} className="text-right" title={hint}>
                {title}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {item.groups.map((group) => (
            <TableRow key={group.value}>
              <TableCell className="max-w-56 truncate font-mono text-[0.8125rem]" title={group.value}>
                {group.value}
                {group.rows < FEWEST && (
                  <span className="ml-2 font-sans text-xs text-muted-foreground">
                    <Trans>too few to compare</Trans>
                  </span>
                )}
              </TableCell>
              <TableCell className="text-right tabular-nums">{count(group.rows)}</TableCell>
              {RATES.map(([name]) => (
                <TableCell key={name} className="text-right tabular-nums">
                  {group[name] === null ? "–" : percent(group[name], 1)}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="text-xs text-muted-foreground">
        <Trans>
          The line in each bar is at {FAIR}, the four-fifths rule. The measures contradict each other for groups that
          really differ, so decide which one counts for this use.
        </Trans>
      </p>
    </div>
  </Plot>
);
