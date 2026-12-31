import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQueries } from "@tanstack/react-query";
import { cn } from "cn";
import { BrainCircuitIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { evaluationGetOptions, type Version } from "@/shared/api";
import { EmptyState } from "@/shared/kit";
import { fixed, metric, shortHash } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Card } from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { LINES, Lines, MOST_LINES, Plot, PLOTS, reportRead } from "@/widgets/evaluation-report";

import { bestOf, COUNTS } from "../model/compare";
import { madeOf } from "../model/estimators";

type Measured = { metrics: Record<string, number>; minimized: string[] } | undefined;

type MetricProps = {
  name: string;
  measured: Measured[];
  change: boolean;
  /** Whether no value is better than another. */
  neutral?: boolean;
};

/** Values of every version in one row, and with two versions the change between them. */
export function MetricRow({ name, measured, change, neutral }: MetricProps) {
  const values = measured.map((item) => item?.metrics[name]);
  const minimize = measured.some((item) => item?.minimized.includes(name));
  const best = neutral ? null : bestOf(values, minimize);
  const [older, newer] = values;
  const moved = (newer ?? 0) - (older ?? 0);
  const good = minimize ? moved < 0 : moved > 0;
  return (
    <TableRow>
      <TableCell className="font-mono text-[0.8125rem]">{name}</TableCell>
      {values.map((value, index) => (
        <TableCell key={index} className={cn("tabular-nums", value === best && best !== null && "font-extrabold")}>
          {metric(value)}
          {value === best && best !== null && !change && (
            <span className="ml-1.5 text-xs font-normal text-success-ink">
              <Trans>best</Trans>
            </span>
          )}
        </TableCell>
      ))}
      {change && (
        <TableCell
          className={cn(
            "pr-5 text-right tabular-nums",
            neutral || Math.abs(moved) < 0.0005
              ? "text-muted-foreground"
              : good
                ? "text-success-ink"
                : "text-destructive-ink",
          )}
        >
          {moved > 0 ? "+" : ""}
          {Number.isInteger(moved) && neutral ? moved : fixed(moved, 3)}{" "}
          {!neutral && Math.abs(moved) >= 0.0005 && (good ? t`better` : t`worse`)}
        </TableCell>
      )}
    </TableRow>
  );
}

/** The curves of all versions over each other, from their newest evaluations. */
function Overlay({ versions }: { versions: Version[] }) {
  const { project, query } = useEnvironment();
  const measured = versions.flatMap((version) => {
    const evaluation = version.evaluations[0];
    return evaluation ? [{ version: version.version, evaluation }] : [];
  });
  const found = useQueries({
    queries: measured.map(({ evaluation }) => ({
      ...evaluationGetOptions({
        path: { project, node: evaluation.node, fingerprint: evaluation.fingerprint },
        query,
      }),
      staleTime: Number.POSITIVE_INFINITY,
    })),
  });
  const reports = found.map((item) => reportRead(item.data?.report));
  const classes = [...new Set(reports.flatMap((report) => Object.keys(report.class_curves)))];
  const [picked, setPicked] = useState("");
  const chosen = classes.includes(picked) ? picked : classes[0];
  const nodes = new Set(measured.map(({ evaluation }) => evaluation.node));
  const plots = Object.entries(PLOTS).flatMap(([name, plot]) => {
    const curves = Object.fromEntries(
      reports.flatMap((report, index) => {
        const points = (chosen ? report.class_curves[chosen] : report.curves)?.[name];
        return points?.length ? [[t`version ${measured[index]?.version ?? ""}`, points]] : [];
      }),
    );
    return Object.keys(curves).length > 1 ? [{ name, plot, curves }] : [];
  });
  if (!plots.length) return null;
  return (
    <div className="space-y-4">
      {(chosen || nodes.size > 1) && (
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
          {chosen && (
            <>
              <Trans>Curves of the class</Trans>
              <Select value={chosen} onValueChange={setPicked}>
                <SelectTrigger size="sm" aria-label={t`Class`} className="font-mono text-[0.8125rem]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {classes.map((name) => (
                    <SelectItem key={name} value={name} className="font-mono text-[0.8125rem]">
                      {name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </>
          )}
          {nodes.size > 1 && t`These versions were measured by different evaluations, so compare them with care.`}
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {plots.map(({ name, plot: { title, hint, ...rest }, curves }) => (
          <Plot key={name} title={title} hint={hint}>
            <Lines curves={curves} {...rest} />
          </Plot>
        ))}
      </div>
    </div>
  );
}

/** Several versions side by side, the oldest first. */
export function CompareTab({ versions }: { versions: Version[] }) {
  if (versions.length < 2) {
    return (
      <EmptyState icon={BrainCircuitIcon} title={t`Tick versions to compare them`}>
        <Trans>Use the boxes in the list of versions. Up to {MOST_LINES} fit beside each other.</Trans>
      </EmptyState>
    );
  }
  const ordered = versions.toSorted((a, b) => Number(a.version) - Number(b.version));
  const names = (of: (version: Version) => object) => [
    ...new Set(ordered.flatMap((version) => Object.keys(of(version)))),
  ];
  const pair = ordered.length === 2;
  const unlabeled = ordered.every((version) => version.target === "");
  const evaluated = names((version) => version.evaluations[0]?.metrics ?? {});
  const facts: [string, (version: Version) => string][] = [
    [t`Tags`, (version) => version.tags.join(", ")],
    [t`Training data`, (version) => version.trained_on],
    [t`Commit`, (version) => shortHash(version.snapshot.commit)],
    [t`Lockfile`, (version) => version.lock],
    [t`Estimator`, madeOf],
    [t`Features`, (version) => version.features.join(", ")],
    ...names((version) => version.params).map((name): [string, (version: Version) => string] => [
      name,
      (version) =>
        textOf(version.params[name], version.params[name] === undefined ? "–" : JSON.stringify(version.params[name])),
    ]),
  ];
  const heading = (text: string) => (
    <TableRow className="hover:bg-transparent">
      <TableCell colSpan={ordered.length + (pair ? 2 : 1)} className="pt-5 text-xs font-bold text-muted-foreground">
        {text}
      </TableCell>
    </TableRow>
  );
  return (
    <div className="space-y-6">
      <Card className="overflow-hidden py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                <Trans>Measure</Trans>
              </TableHead>
              {ordered.map((version, index) => (
                <TableHead key={version.snapshot.fingerprint}>
                  <span className="flex items-center gap-2">
                    <span
                      className="size-3 rounded-full border"
                      style={{ background: LINES[index]?.color }}
                      aria-hidden
                    />
                    <Trans>Version {version.version}</Trans>
                  </span>
                </TableHead>
              ))}
              {pair && (
                <TableHead className="text-right">
                  <Trans>Change</Trans>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {heading(
              unlabeled ? t`In the rows it learned from` : t`While it was trained, on rows it did not learn from`,
            )}
            {names((version) => version.metrics).map((name) => (
              <MetricRow
                key={name}
                name={name}
                measured={ordered}
                change={pair}
                neutral={unlabeled && COUNTS.has(name)}
              />
            ))}
            {evaluated.length > 0 && heading(t`In its newest evaluation`)}
            {evaluated.map((name) => (
              <MetricRow
                key={name}
                name={name}
                measured={ordered.map((version) => version.evaluations[0])}
                change={pair}
              />
            ))}
            {heading(t`What it was trained from`)}
            {facts.map(([name, of]) => {
              const values = ordered.map(of);
              const same = values.every((value) => value === values[0]);
              return (
                <TableRow key={name}>
                  <TableCell>{name}</TableCell>
                  {values.map((value, index) => (
                    <TableCell
                      key={index}
                      className={cn("max-w-64 truncate font-mono text-xs", same && "text-muted-foreground")}
                      title={value}
                    >
                      {value || "–"}
                    </TableCell>
                  ))}
                  {pair && (
                    <TableCell className="pr-5 text-right text-xs text-muted-foreground">
                      {same ? t`same` : t`changed`}
                    </TableCell>
                  )}
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>
      <Overlay versions={ordered} />
    </div>
  );
}
