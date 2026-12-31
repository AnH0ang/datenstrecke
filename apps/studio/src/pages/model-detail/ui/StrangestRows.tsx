import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ChevronRightIcon, LockIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { modelStrangestListOptions, type ModelStrangestListOutput, type Version } from "@/shared/api";
import { EmptyState, Loaded, StatusBadge } from "@/shared/kit";
import { count, metric } from "@/shared/lib/format";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { RowDetails, type RowValues, valueShow } from "@/widgets/evaluation-report";

import { placeOf, reasonsShow, reasonsTell } from "../model/scores";

type Props = { node: string; version: Version; edges: number[]; onTry: (values: RowValues) => void };

/** The rows of the training data that are the most unlike the others, each with what makes it strange. */
export function StrangestRows({ node, version, edges, onTry }: Props) {
  const { project, query, allowed } = useEnvironment();
  const blocked = allowed("dataset:preview");
  const rows = useQuery({
    ...modelStrangestListOptions({ path: { project, node, fingerprint: version.snapshot.fingerprint }, query }),
    enabled: !blocked,
    // The rows of a snapshot never change.
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (blocked)
    return (
      <EmptyState icon={LockIcon} title={t`The rows are not shown`}>
        {blocked}
      </EmptyState>
    );
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>The strangest rows</Trans>
        </CardTitle>
        <CardDescription>
          {rows.data
            ? t`${count(rows.data.rows.length)} of ${plural(rows.data.total, { one: "# row", other: "# rows" })} that the version learned from, with what makes them strange`
            : t`The model scores the rows again, which takes a few seconds`}
        </CardDescription>
      </CardHeader>
      {rows.data ? (
        <Rows found={rows.data} edges={edges} onTry={onTry} />
      ) : (
        <div className="px-5 pb-5">
          <Loaded query={rows}>{() => null}</Loaded>
        </div>
      )}
    </Card>
  );
}

type RowsProps = { found: ModelStrangestListOutput; edges: number[]; onTry: Props["onTry"] };

function Rows({ found, edges, onTry }: RowsProps) {
  const [open, setOpen] = useState(0);
  // What only identifies a row comes first, and what the model looked at behind it.
  const others = found.columns.map((column) => column.name).filter((name) => !found.features.includes(name));
  return (
    <ol className="divide-y border-t">
      {found.rows.map((row, index) => (
        <li key={index}>
          <button
            type="button"
            aria-expanded={open === index}
            className="flex w-full items-center gap-4 px-5 py-3 text-left hover:bg-accent"
            onClick={() => setOpen(open === index ? -1 : index)}
          >
            <span className="w-6 shrink-0 text-right text-sm font-bold tabular-nums">{index + 1}</span>
            <span className="min-w-0 flex-1 space-y-0.5">
              <span className="block truncate font-mono text-xs">
                {others
                  .slice(0, 2)
                  .map((name) => `${name} ${valueShow(row.values[name])}`)
                  .join(" · ") || t`Row ${index + 1}`}
              </span>
              <span className="block truncate text-xs text-muted-foreground">{reasonsTell(reasonsShow(row))}</span>
            </span>
            {/* On a phone, the badge stands below the score. */}
            <span className="flex shrink-0 flex-col items-end gap-1 sm:flex-row-reverse sm:items-center sm:gap-4">
              <span className="flex items-center gap-2">
                <span className="hidden h-3 w-24 overflow-hidden rounded-full border bg-secondary-background sm:block">
                  <span
                    className={cn("block h-full", row.marked ? "bg-chart-1" : "bg-chart-2")}
                    style={{ width: `${placeOf(row.score, edges) * 100}%` }}
                  />
                </span>
                <span className="w-12 text-right text-sm font-bold tabular-nums">{metric(row.score)}</span>
              </span>
              {row.marked && (
                <StatusBadge tone="warning">
                  <Trans>Marked</Trans>
                </StatusBadge>
              )}
            </span>
            <ChevronRightIcon className={cn("size-4 shrink-0 transition-transform", open === index && "rotate-90")} />
          </button>
          {open === index && (
            <RowDetails
              row={{ ...row, reasons: reasonsShow(row) }}
              names={[...others, ...found.features]}
              title={t`What moved its score the most`}
              chance={false}
              onTry={onTry}
            />
          )}
        </li>
      ))}
    </ol>
  );
}
