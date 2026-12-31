import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { evaluationRowList, type EvaluationRowListOutput } from "@/shared/api";
import { Loaded, Name } from "@/shared/kit";
import { count, metric, percent } from "@/shared/lib/format";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";

import type { Cell } from "./Confusion";
import { RowDetails, type RowValues, valueShow } from "./RowDetails";

/** Which rows are wanted: those of a cell, or without one those that are predicted the worst. */
export type Wanted = Partial<Cell> & { threshold?: number | undefined };

type Props = {
  node: string;
  fingerprint: string;
  wanted: Wanted | null;
  onClose: () => void;
  /** Opens a row in the what-if form. */
  onTry?: ((values: RowValues) => void) | undefined;
};

function Rows({ found, onTry }: { found: EvaluationRowListOutput; onTry: Props["onTry"] }) {
  const [open, setOpen] = useState(0);
  const chance = found.outcomes.some(Boolean);
  // What the model looked at comes first, and what only identifies the row comes before it.
  const others = found.columns
    .map((column) => column.name)
    .filter((name) => !found.features.includes(name) && name !== found.target);
  if (!found.rows.length)
    return (
      <p className="p-5 text-sm text-muted-foreground">
        <Trans>No rows here.</Trans>
      </p>
    );
  return (
    <ul className="divide-y">
      {found.rows.map((row, index) => (
        <li key={index}>
          <button
            type="button"
            aria-expanded={open === index}
            className="flex w-full items-center gap-4 px-5 py-3 text-left hover:bg-accent"
            onClick={() => setOpen(open === index ? -1 : index)}
          >
            <span className="min-w-0 flex-1 truncate font-mono text-xs">
              {others
                .slice(0, 2)
                .map((name) => `${name} ${valueShow(row.values[name])}`)
                .join(" · ") || t`Row ${index + 1}`}
            </span>
            <span className="shrink-0 text-xs text-muted-foreground">
              <Trans>
                is <span className="font-mono text-foreground">{valueShow(row.actual)}</span>, said{" "}
                <span className="font-mono text-foreground">
                  {typeof row.predicted === "number" ? metric(row.predicted) : valueShow(row.predicted)}
                </span>
              </Trans>
              {found.outcomes.length === 1 && chance && ` (${percent(row.outputs[0] ?? 0)})`}
            </span>
          </button>
          {open === index && (
            <RowDetails
              row={row}
              names={[...others, ...found.features]}
              title={t`What moved this prediction the most`}
              chance={chance}
              onTry={onTry}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

/** The rows behind a number of an evaluation, each with the reasons of its prediction. */
export function RowsSheet({ node, fingerprint, wanted, onClose, onTry }: Props) {
  const { project, env, query } = useEnvironment();
  const rows = useQuery({
    queryKey: ["evaluation-rows", project, env, node, fingerprint, wanted],
    queryFn: async () =>
      (
        await evaluationRowList({
          path: { project, node, fingerprint },
          query,
          body: {
            actual: wanted?.actual ?? null,
            predicted: wanted?.predicted ?? null,
            threshold: wanted?.threshold ?? null,
          },
          throwOnError: true,
        })
      ).data,
    enabled: wanted !== null,
    // The rows of a snapshot never change.
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const right = wanted?.actual === wanted?.predicted;
  return (
    <Sheet open={wanted !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full sm:max-w-140">
        <SheetHeader>
          <SheetTitle>
            {wanted?.actual === undefined ? (
              t`The largest errors`
            ) : (
              <Trans>
                Is <Name>{wanted.actual}</Name>, predicted <Name>{wanted.predicted}</Name>
              </Trans>
            )}
          </SheetTitle>
          <SheetDescription>
            {rows.data
              ? right && wanted?.actual !== undefined
                ? t`${count(rows.data.rows.length)} of ${plural(rows.data.total, { one: "# row", other: "# rows" })}, the least certain first`
                : t`${count(rows.data.rows.length)} of ${plural(rows.data.total, { one: "# row", other: "# rows" })}, the furthest off first`
              : t`The model scores the rows again, which takes a few seconds`}
          </SheetDescription>
        </SheetHeader>
        <div className="min-h-0 flex-1 overflow-auto">
          {rows.data ? (
            <Rows key={JSON.stringify(wanted)} found={rows.data} onTry={onTry} />
          ) : (
            <div className="p-5">
              <Loaded query={rows}>{() => null}</Loaded>
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
