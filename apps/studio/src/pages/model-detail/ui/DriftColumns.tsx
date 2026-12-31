import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import { StatusBadge } from "@/shared/kit";
import { figure, percent } from "@/shared/lib/format";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { type DriftColumn, MEASURES, reachOf, stateOf } from "../model/drift";

const FILLS = { failed: "bg-destructive", warned: "bg-warning", passed: "bg-success" };
const KINDS = { number: "numbers", time: "times", category: "categories", text: t`free text` };
/** The bound stands in the middle of the bar, so that there is room for what lies beyond it. */
const wide = (column: DriftColumn) => `${Math.min(reachOf(column) / 2, 1) * 100}%`;

type Props = { columns: DriftColumn[]; picked: string; onPick: (name: string) => void };

/** Every column with how far it moved, and how much the model depends on it. */
export function DriftColumns({ columns, picked, onPick }: Props) {
  const heaviest = Math.max(...columns.map(({ importance }) => importance ?? 0), 0.01);
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>
            <Trans>Column</Trans>
          </TableHead>
          <TableHead className="w-2/5">
            <Trans>Drift</Trans>
          </TableHead>
          <TableHead>
            <Trans>Importance</Trans>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {columns.map((column) => {
          const { name, status, measure, value, importance, judged, feature, kind } = column;
          const chosen = name === picked;
          const state = stateOf(column);
          return (
            <TableRow
              key={name}
              data-state={chosen ? "selected" : undefined}
              className={cn("h-14 cursor-pointer", chosen && "on-main")}
              onClick={() => onPick(name)}
            >
              <TableCell className="max-w-48">
                <button
                  type="button"
                  aria-pressed={chosen}
                  className="block max-w-full truncate font-mono text-[0.8125rem] font-medium"
                  title={name}
                >
                  {name}
                </button>
                <span className={cn("text-xs", !chosen && "text-muted-foreground")}>
                  {KINDS[kind]}
                  {!feature && `, ${t`no feature`}`}
                </span>
              </TableCell>
              <TableCell>
                <div className="flex items-center gap-3">
                  <span
                    className="relative h-3 min-w-12 flex-1 overflow-hidden rounded-full border bg-secondary-background"
                    title={t`The line is the bound, ${MEASURES[measure].title} ${figure(column.max)}`}
                  >
                    <span
                      className={cn("block h-full border-r", judged ? FILLS[status] : "bg-muted-foreground/50")}
                      style={{ width: wide(column) }}
                    />
                    <span className="absolute inset-y-0 left-1/2 w-(--line) bg-border" />
                  </span>
                  <StatusBadge tone={state.tone} className="w-24 justify-center">
                    {state.title}
                  </StatusBadge>
                </div>
                <span className={cn("text-xs tabular-nums", !chosen && "text-muted-foreground")}>
                  {MEASURES[measure].title} {figure(value)}
                </span>
              </TableCell>
              <TableCell>
                {importance === null ? (
                  "–"
                ) : (
                  <div className="flex items-center gap-2 text-xs tabular-nums">
                    <span className="h-3 w-16">
                      <span
                        className="block h-full min-w-1 rounded-xs border bg-chart-2"
                        style={{ width: `${(importance / heaviest) * 100}%` }}
                      />
                    </span>
                    {percent(importance)}
                  </div>
                )}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
