import { useQueries, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { GitCompareArrowsIcon } from "lucide-react";
import { useState } from "react";

import { type Compared, comparisonOptions, summary } from "@/entities/comparison";
import { useEnvironment } from "@/entities/environment";
import { useCheck } from "@/entities/flow";
import { useAllowed } from "@/entities/session";
import { BuildButton } from "@/features/build-start";
import { type DataChangeListOutput, dataChangeListOptions, errorText } from "@/shared/api";
import { Ago, Hint, Loaded, Name, StatusBadge } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Spinner } from "@/shared/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ComparisonSheet, RowsChanged } from "@/widgets/snapshot-comparison";

type Change = DataChangeListOutput["changes"][number];

/** The tables of the branch that hold something else than in `prod`. Their rows are only compared on request. */
export function DataChanges() {
  const { path, project, env, query, allowed } = useEnvironment();
  const prod = useAllowed(project, "prod");
  const blocked = allowed("dataset:read") ?? prod("dataset:read");
  const found = useQuery({ ...dataChangeListOptions({ path, query }), enabled: !blocked });
  const [asked, setAsked] = useState(false);
  const count = found.data?.changes.filter((change) => change.before).length ?? 0;
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>What changes in the data</CardTitle>
        <CardDescription>
          {blocked ?? (
            <>
              Tables that hold something else in <Name>{env}</Name> than in <Name>prod</Name>. Click one for the
              details.
            </>
          )}
        </CardDescription>
        {count > 0 && (
          <CardAction className="max-sm:col-start-1 max-sm:row-span-1 max-sm:row-start-3 max-sm:mt-2 max-sm:justify-self-start">
            <Button size="sm" variant="outline" disabled={asked} onClick={() => setAsked(true)}>
              <GitCompareArrowsIcon /> Compare the rows
            </Button>
          </CardAction>
        )}
      </CardHeader>
      {!blocked && (
        <Loaded query={found} rows={2}>
          {({ changes }) =>
            changes.length ? (
              <Changes changes={changes} asked={asked} />
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t px-5 py-4 text-sm text-muted-foreground">
                <span>Nothing was built here since the branch left prod, so both hold the same data.</span>
                <BuildButton size="sm" variant="outline" label="Build the branch" />
              </div>
            )
          }
        </Loaded>
      )}
    </Card>
  );
}

function Changes({ changes, asked }: { changes: Change[]; asked: boolean }) {
  const { project, env } = useEnvironment();
  const check = useCheck();
  const [opened, setOpened] = useState<Compared | null>(null);
  const pairs = changes.flatMap(({ node, before, after }) =>
    before
      ? [{ project, env, node, before: { ...before, environment: "prod" }, after: { ...after, environment: env } }]
      : [],
  );
  const [done, setDone] = useState(0);
  // One after the other, because each of them can read two large tables.
  const results = useQueries({
    queries: pairs.map((pair, index) => ({ ...comparisonOptions(pair), enabled: asked && index <= done })),
  });
  const settled = results.findIndex((result) => !result.data && !result.error);
  const next = settled < 0 ? pairs.length : settled;
  if (asked && next !== done) setDone(next);
  const steps = check.data?.steps ?? {};
  const step = (node: string) => Object.values(steps).find((item) => item.outputs.includes(node));
  return (
    <>
      <Table className="border-t">
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">Dataset</TableHead>
            <TableHead className="text-right">Rows</TableHead>
            <TableHead>Columns</TableHead>
            <TableHead className="pr-5">Rows that differ</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {changes.map(({ node, before, after, columns }) => {
            const index = pairs.findIndex((pair) => pair.node === node);
            const result = results[index];
            const stale = step(node);
            return (
              <TableRow
                key={node}
                className={cn(before && "cursor-pointer")}
                onClick={() => setOpened(pairs[index] ?? null)}
              >
                <TableCell className="pl-5">
                  <div className="flex items-center gap-2">
                    {before ? (
                      // The row is only a larger target for the mouse. The keyboard and screen readers have this button.
                      <button
                        type="button"
                        className="font-mono text-[0.8125rem] hover:underline"
                        aria-haspopup="dialog"
                        onClick={(event) => {
                          event.stopPropagation();
                          setOpened(pairs[index] ?? null);
                        }}
                      >
                        {node}
                      </button>
                    ) : (
                      <span className="font-mono text-[0.8125rem]">{node}</span>
                    )}
                    {stale && !stale.settled && (
                      <Hint text="The branch or its sources changed after this was built. Build it to compare what it gives now">
                        <span tabIndex={0}>
                          <StatusBadge tone="warning">Stale</StatusBadge>
                        </span>
                      </Hint>
                    )}
                  </div>
                  <div className="text-xs text-muted-foreground max-sm:min-w-36 max-sm:whitespace-normal">
                    Built <Ago at={after.built_at} />
                    {before && (
                      <>
                        , in prod <Ago at={before.built_at} />
                      </>
                    )}
                  </div>
                </TableCell>
                <TableCell className="text-right">
                  <RowsChanged before={before?.rows} after={after.rows} />
                </TableCell>
                <TableCell className="whitespace-normal">{before ? <Columns columns={columns} /> : ""}</TableCell>
                <TableCell className="pr-5 whitespace-normal" aria-live="polite">
                  {!before ? (
                    <StatusBadge tone="success">New</StatusBadge>
                  ) : result?.data ? (
                    summary(result.data)
                  ) : result?.error ? (
                    <span className="text-destructive-ink">{errorText(result.error)}</span>
                  ) : asked ? (
                    <span className="flex items-center gap-2 text-muted-foreground">
                      {index === done ? <Spinner className="size-3.5" /> : "Waiting…"}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">Not compared</span>
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <ComparisonSheet compared={opened} onClose={() => setOpened(null)} />
    </>
  );
}

/** What is different in the schema: "1 new, 2 gone". The names are in the hint. */
function Columns({ columns }: { columns: Change["columns"] }) {
  if (!columns.length) return <span className="text-muted-foreground">The same</span>;
  const kinds = [
    { word: "new", names: columns.filter((column) => !column.before) },
    { word: "gone", names: columns.filter((column) => !column.after) },
    { word: "retyped", names: columns.filter((column) => column.before && column.after) },
  ].filter(({ names }) => names.length);
  return (
    <Hint text={kinds.map(({ word, names }) => `${names.map((column) => column.name).join(", ")}: ${word}`).join(". ")}>
      <span tabIndex={0}>{kinds.map(({ word, names }) => `${names.length} ${word}`).join(", ")}</span>
    </Hint>
  );
}
