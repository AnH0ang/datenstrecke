import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ChartLineIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { CheckBadge, CheckChart } from "@/entities/run";
import { modelQualityListOptions, type ModelQualityListOutput } from "@/shared/api";
import { EmptyState, Loaded, Name, StatusBadge } from "@/shared/kit";
import { count, metric, moment } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { BELOW } from "../model/below";
import { versionMarks } from "../model/drift";
import { metricFirst, metricNames, type QualityBuild, qualityLine, trendOf } from "../model/quality";

type Evaluation = ModelQualityListOutput["evaluations"][number];
const MOST_COLUMNS = 5;

/** What the newest build says against the first one of the same version. */
function TrendLine({ builds, name }: { builds: QualityBuild[]; name: string }) {
  const trend = trendOf(builds, name);
  const last = builds.at(-1);
  if (!trend) {
    return (
      <p className="text-sm text-muted-foreground">
        <Trans>
          <Name>{name}</Name> is {metric(last?.metrics[name])}. The next build shows whether version {last?.version}{" "}
          gets better or worse.
        </Trans>
      </p>
    );
  }
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <StatusBadge tone={trend.same ? "neutral" : trend.worse ? "warning" : "success"}>
        {trend.same ? t`About the same` : trend.worse ? t`Worse` : t`Better`}
      </StatusBadge>
      <span>
        <Trans>
          <Name>{name}</Name> is {metric(trend.now)}. It was {metric(trend.before)} when version {last?.version} was
          measured first, on {moment(trend.since)}.
        </Trans>
      </span>
    </p>
  );
}

function Builds({ builds, shown }: { builds: QualityBuild[]; shown: string }) {
  const names = [shown, ...metricNames(builds).filter((name) => name !== shown)].slice(0, MOST_COLUMNS);
  return (
    <Card className="overflow-hidden py-0">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>
              <Trans>Built</Trans>
            </TableHead>
            <TableHead>
              <Trans>Version</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Rows</Trans>
            </TableHead>
            {names.map((name) => (
              <TableHead key={name} className="text-right font-mono text-[0.8125rem]">
                {name}
              </TableHead>
            ))}
            <TableHead>
              <Trans>Checks</Trans>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {builds.toReversed().map((build) => (
            <TableRow key={build.fingerprint}>
              <TableCell className="whitespace-nowrap">{moment(build.built_at)}</TableCell>
              <TableCell className="tabular-nums">{build.version || "–"}</TableCell>
              <TableCell className="text-right tabular-nums">{count(build.rows)}</TableCell>
              {names.map((name) => (
                <TableCell key={name} className={cn("text-right tabular-nums", name === shown && "font-bold")}>
                  {metric(build.metrics[name])}
                </TableCell>
              ))}
              <TableCell>
                {build.bounds.length || build.status !== "passed" ? (
                  <CheckBadge status={build.status} />
                ) : (
                  <span className="text-muted-foreground">
                    <Trans>none</Trans>
                  </span>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

function OneEvaluation({
  evaluation,
  main,
  evaluations,
  onPick,
}: {
  evaluation: Evaluation;
  main: string;
  evaluations: Evaluation[];
  onPick: (node: string) => void;
}) {
  const { builds, recorded, node } = evaluation;
  const [picked, setPicked] = useState("");
  const names = metricNames(builds);
  const shown = names.includes(picked) ? picked : metricFirst(builds, main);
  const line = qualityLine(builds, shown);
  return (
    <div className="space-y-4">
      <Card className="gap-5 py-5">
        <CardHeader className="px-5">
          <CardTitle className="font-mono text-[0.9375rem]">{node}</CardTitle>
          <CardDescription>
            {recorded
              ? t`What was predicted before the truth was known, measured now that it is`
              : t`What each version says about the rows that this evaluation reads`}
            {". "}
            {plural(builds.length, { one: "# build", other: "# builds" })}
          </CardDescription>
          {evaluations.length > 1 && (
            <CardAction className={BELOW}>
              <Select value={node} onValueChange={onPick}>
                <SelectTrigger size="sm" aria-label={t`Evaluation`} className="font-mono text-[0.8125rem]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {evaluations.map((item) => (
                    <SelectItem key={item.node} value={item.node} className="font-mono text-[0.8125rem]">
                      {item.node}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </CardAction>
          )}
        </CardHeader>
        {shown && (
          <CardContent className="space-y-5 px-5">
            <ToggleGroup
              type="single"
              variant="outline"
              size="sm"
              spacing={1}
              className="flex-wrap"
              aria-label={t`Metric`}
              value={shown}
              onValueChange={(next) => next && setPicked(next)}
            >
              {names.map((name) => (
                <ToggleGroupItem key={name} value={name} className="font-mono text-xs">
                  {name}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
            <TrendLine builds={builds} name={shown} />
            {line.length > 1 && <CheckChart axes results={line} marks={versionMarks(builds)} className="h-72" />}
            {!recorded && (
              <p className="border-t border-border/20 pt-4 text-xs text-muted-foreground">
                <Trans>
                  To see how good the predictions turned out to be, keep them, join the truth once it is known, and
                  evaluate the result with <Name>recorded: true</Name>.
                </Trans>
              </p>
            )}
          </CardContent>
        )}
      </Card>
      {builds.length > 0 && <Builds builds={builds} shown={shown} />}
    </div>
  );
}

/** Whether the model gets worse: the metrics of all its evaluations, build by build. */
export function QualityTab({ node, main }: { node: string; main: string }) {
  const { project, query } = useEnvironment();
  const [picked, setPicked] = useState("");
  const quality = useQuery(modelQualityListOptions({ path: { project, node }, query }));
  return (
    <Loaded query={quality}>
      {({ evaluations }) => {
        const chosen =
          evaluations.find((item) => item.node === picked) ??
          evaluations.find((item) => item.builds.length) ??
          evaluations[0];
        return chosen ? (
          <OneEvaluation
            key={chosen.node}
            evaluation={chosen}
            main={main}
            evaluations={evaluations}
            onPick={setPicked}
          />
        ) : (
          <EmptyState icon={ChartLineIcon} title={t`Nothing measures this model yet`}>
            <Trans>Add an evaluate transform that reads it. Each build of the evaluation then adds a point here.</Trans>
          </EmptyState>
        );
      }}
    </Loaded>
  );
}
