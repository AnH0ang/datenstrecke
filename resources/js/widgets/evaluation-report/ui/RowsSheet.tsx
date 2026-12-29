import { useQuery } from "@tanstack/react-query";
import { FlaskConicalIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { evaluationRowList, type EvaluationRowListOutput } from "@/shared/api";
import { Loaded, Name } from "@/shared/kit";
import { count, metric, plural } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Button } from "@/shared/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/shared/ui/sheet";

import { percent } from "../model/report";
import type { Cell } from "./Confusion";
import { Reasons } from "./Reasons";

/** Which rows are wanted: those of a cell, or without one those that are predicted the worst. */
export type Wanted = Partial<Cell> & { threshold?: number | undefined };
export type RowValues = Record<string, unknown>;

type Props = {
  node: string;
  fingerprint: string;
  wanted: Wanted | null;
  onClose: () => void;
  /** Opens a row in the what-if form. */
  onTry?: ((values: RowValues) => void) | undefined;
};

const shown = (value: unknown) => (value === null ? "–" : textOf(value, JSON.stringify(value)));

function Rows({ found, onTry }: { found: EvaluationRowListOutput; onTry: Props["onTry"] }) {
  const [open, setOpen] = useState(0);
  const chance = found.outcomes.some(Boolean);
  // What the model looked at comes first, and what only identifies the row comes before it.
  const others = found.columns
    .map((column) => column.name)
    .filter((name) => !found.features.includes(name) && name !== found.target);
  if (!found.rows.length) return <p className="p-5 text-sm text-muted-foreground">No rows here.</p>;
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
                .map((name) => `${name} ${shown(row.values[name])}`)
                .join(" · ") || `Row ${index + 1}`}
            </span>
            <span className="shrink-0 text-xs text-muted-foreground">
              is <span className="font-mono text-foreground">{shown(row.actual)}</span>, said{" "}
              <span className="font-mono text-foreground">
                {typeof row.predicted === "number" ? metric(row.predicted) : shown(row.predicted)}
              </span>
              {found.outcomes.length === 1 && chance && ` at ${percent(row.outputs[0] ?? 0)}`}
            </span>
          </button>
          {open === index && (
            <div className="space-y-4 bg-card px-5 pt-1 pb-5">
              {row.reasons.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-xs font-bold">What moved this prediction the most</h4>
                  <Reasons reasons={row.reasons} chance={chance} />
                </div>
              )}
              <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs">
                {[...others, ...found.features].map((name) => (
                  <div key={name} className="flex justify-between gap-3">
                    <dt className="truncate font-mono text-muted-foreground">{name}</dt>
                    <dd className="truncate font-mono" title={shown(row.values[name])}>
                      {shown(row.values[name])}
                    </dd>
                  </div>
                ))}
              </dl>
              {onTry && (
                <Button size="sm" variant="outline" onClick={() => onTry(row.values)}>
                  <FlaskConicalIcon /> What if it were different?
                </Button>
              )}
            </div>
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
              "The largest errors"
            ) : (
              <>
                Is <Name>{wanted.actual}</Name>, predicted <Name>{wanted.predicted}</Name>
              </>
            )}
          </SheetTitle>
          <SheetDescription>
            {rows.data
              ? `${count(rows.data.rows.length)} of ${plural(rows.data.total, "row")}, ${right && wanted?.actual !== undefined ? "the least certain" : "the furthest off"} first`
              : "The model scores the rows again, which takes a few seconds"}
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
