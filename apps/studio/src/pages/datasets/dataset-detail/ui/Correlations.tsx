import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ChartColumnIcon } from "lucide-react";

import { columnKind } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { type RelationListOutput, relationListOptions, type RelationMeasure } from "@/shared/api";
import { Combobox, Hint, IconButton, Loading, Problem } from "@/shared/kit";
import { count, fixed } from "@/shared/lib/format";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

type Relation = RelationListOutput["relations"][number];
const MEASURES: Record<RelationMeasure, string> = {
  pearson: t`Pearson correlation: a line through both columns, from -1 to 1`,
  correlation_ratio: t`Correlation ratio: how much of the number the groups explain, from 0 to 1`,
  cramers_v: t`Cramér's V: how far one value tells the other, from 0 to 1`,
};
const strength = (item: Relation) => Math.abs(item.value ?? 0);
/** Two digits, and never a minus in front of nothing. */
const written = (value: number | null) => (value === null ? "–" : fixed(Math.round(value * 100) / 100 || 0, 2));
const tint = (value: number | null) =>
  value === null
    ? "transparent"
    : `color-mix(in oklab, var(${value < 0 ? "--chart-1" : "--chart-2"}) ${Math.round(Math.abs(value) * 70)}%, var(--card))`;

/** From all rows, or evenly from many of them. */
const basis = ({ rows, total }: RelationListOutput) =>
  rows < total
    ? t`Measured on ${count(rows)} of ${count(total)} rows, taken evenly.`
    : t`From all ${count(total)} rows.`;

type Props = {
  node: string;
  /** The fingerprint of an older snapshot, or nothing for the current one. */
  snapshot: string;
  columns: { name: string; type: string }[];
  /** The column that the others are compared with. */
  target: string;
  onTarget: (target: string) => void;
  /** Shows two columns in a chart. */
  onPair: (a: string, b: string) => void;
};

/** What goes together: every column with a target, and every pair of columns. */
export function Correlations({ node, snapshot, columns, target, onTarget, onPair }: Props) {
  const { path, allowed, ...environment } = useEnvironment();
  const query = { ...environment.query, ...(snapshot ? { snapshot } : {}) };
  const options = { enabled: !allowed("dataset:read"), staleTime: 300_000, retry: false };
  const all = useQuery({ ...relationListOptions({ path: { ...path, node }, query }), ...options });
  const one = useQuery({
    ...relationListOptions({ path: { ...path, node }, query: { ...query, target } }),
    ...options,
    enabled: options.enabled && target !== "",
  });
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
      <Card className="gap-4 py-5">
        <CardHeader className="px-5">
          <CardTitle>
            <Trans>Relation to a target</Trans>
          </CardTitle>
          <CardDescription>
            <Trans>Which columns tell something about the one that you want to predict.</Trans>
          </CardDescription>
          <Combobox
            className="mt-2"
            value={target}
            placeholder={t`Choose a target`}
            options={columns
              .filter((column) => columnKind(column.type) !== "nested")
              .map((column) => ({ value: column.name, hint: column.type }))}
            onChange={onTarget}
          />
        </CardHeader>
        <Problem error={target ? one.error : null} blocked={undefined} />
        <CardContent className="px-5">
          {one.data && target ? (
            <ul className="space-y-0.5">
              {one.data.relations
                .toSorted((a, b) => strength(b) - strength(a))
                .map((item) => (
                  <Ranked key={item.b} item={item} onPair={() => onPair(item.b, target)} />
                ))}
            </ul>
          ) : (
            target && !one.error && <Loading rows={4} />
          )}
        </CardContent>
      </Card>
      <Card className="gap-4 py-5">
        <CardHeader className="px-5">
          <CardTitle>
            <Trans>Every pair of columns</Trans>
          </CardTitle>
          <CardDescription>
            {all.data && (
              <>
                {basis(all.data)}{" "}
                {all.data.columns.length + all.data.skipped.length < columns.length &&
                  t`These are the first ${all.data.columns.length} columns. A target is compared with every one.`}{" "}
                {all.data.skipped.length > 0 && t`Left out: ${all.data.skipped.join(", ")}.`}
              </>
            )}{" "}
            <Trans>Click a pair to see it in a chart.</Trans>
          </CardDescription>
        </CardHeader>
        <Problem error={all.error} blocked={undefined} />
        <CardContent className="overflow-x-auto px-5">
          {all.data ? <Matrix found={all.data} onPair={onPair} /> : !all.error && <Loading rows={6} />}
        </CardContent>
      </Card>
    </div>
  );
}

/** One column beside the target. What rises while the target falls goes to the left. */
function Ranked({ item, onPair }: { item: Relation; onPair: () => void }) {
  const width = `${strength(item) * 50}%`;
  return (
    <li className="flex items-center gap-2 text-sm">
      <span className="w-32 shrink-0 truncate font-mono text-[0.8125rem]" title={item.b}>
        {item.b}
      </span>
      <Hint text={MEASURES[item.measure]}>
        <span className="flex flex-1 items-center gap-2" tabIndex={0}>
          <span className="relative h-4 flex-1 rounded-xs bg-muted">
            <span
              className={cn("absolute inset-y-0 border", (item.value ?? 0) < 0 ? "bg-chart-1" : "bg-chart-2")}
              style={(item.value ?? 0) < 0 ? { right: "50%", width } : { left: "50%", width }}
              hidden={!item.value}
            />
            <span className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 bg-border" />
          </span>
          <span className="w-10 text-right text-xs tabular-nums">{written(item.value)}</span>
        </span>
      </Hint>
      <IconButton label={t`Chart of ${item.b}`} size="icon-xs" onClick={onPair}>
        <ChartColumnIcon />
      </IconButton>
    </li>
  );
}

function Matrix({ found, onPair }: { found: RelationListOutput; onPair: (a: string, b: string) => void }) {
  const { columns } = found;
  if (columns.length < 2)
    return (
      <p className="py-6 text-center text-sm text-muted-foreground">
        <Trans>There are no two columns to compare</Trans>
      </p>
    );
  const pairs = new Map(
    found.relations.flatMap((item) => [[`${item.a} ${item.b}`, item] as const, [`${item.b} ${item.a}`, item] as const]),
  );
  const numbered = columns.length <= 14;
  return (
    <table className="border-separate border-spacing-0.5 text-xs">
      <thead>
        <tr>
          <th aria-label={t`Column`} />
          {columns.map((name) => (
            <th key={name} className="h-28 text-center align-bottom font-normal">
              <span
                className="inline-block max-h-28 truncate font-mono text-[0.6875rem] rotate-180 [writing-mode:vertical-rl]"
                title={name}
              >
                {name}
              </span>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {columns.map((row) => (
          <tr key={row}>
            <th className="max-w-36 truncate pr-2 text-right font-mono text-[0.6875rem] font-normal" title={row}>
              {row}
            </th>
            {columns.map((column) => {
              const item = pairs.get(`${row} ${column}`);
              if (!item)
                return <td key={column} className="size-9 rounded-xs bg-muted" aria-label={t`The same column`} />;
              return (
                <td key={column} className="p-0">
                  <Hint
                    text={
                      <Trans>
                        {row} and {column}: {written(item.value)}
                        <br />
                        {MEASURES[item.measure]}
                      </Trans>
                    }
                  >
                    <button
                      type="button"
                      className={cn(
                        "flex items-center justify-center rounded-xs tabular-nums outline-ring hover:outline-2 focus-visible:outline-2",
                        numbered ? "size-9" : "size-6",
                      )}
                      style={{ background: tint(item.value) }}
                      onClick={() => onPair(row, column)}
                      aria-label={t`${row} and ${column}: ${written(item.value)}`}
                    >
                      {numbered && written(item.value).replace("0.", ".")}
                    </button>
                  </Hint>
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
