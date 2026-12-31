import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ActivityIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { modelDriftGetOptions, modelDriftListOptions } from "@/shared/api";
import { Ago, EmptyState, Loaded, Name, StatusBadge } from "@/shared/kit";
import { count, moment } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

import { BELOW } from "../model/below";
import { buildsKept, columnsOf, type Drift, type DriftBuild, type Scored, summaryOf } from "../model/drift";
import { ColumnCard, PredictionCard } from "./DriftCards";
import { DriftColumns } from "./DriftColumns";
import { DriftImportance } from "./DriftImportance";

function Details({ drift, scored, build }: { drift: Drift; scored: Scored; build: DriftBuild }) {
  const columns = columnsOf(drift);
  const [picked, setPicked] = useState("");
  const shown = columns.find((column) => column.name === picked) ?? columns[0];
  // The verdict is the one of the check, so what it leaves out does not count.
  const { state, names } = summaryOf(columns.filter((column) => column.judged));
  const left = columns.filter((column) => !column.judged && column.status === "failed").length;
  return (
    <>
      <div className="flex items-start gap-3 rounded-lg border bg-card px-5 py-4 max-sm:flex-col" role="status">
        <StatusBadge tone={state.tone}>{state.title}</StatusBadge>
        <p className="min-w-0 text-sm">
          {names.length ? (
            <>
              {plural(names.length, {
                one: `# column moved away from the rows that version ${drift.version} learned from:`,
                other: `# columns moved away from the rows that version ${drift.version} learned from:`,
              })}{" "}
              {names.slice(0, 4).map((name, index) => (
                <span key={name}>
                  {index > 0 && ", "}
                  <Name>{name}</Name>
                </span>
              ))}
              {names.length > 4 && ` ${t`and ${names.length - 4} more`}`}.
            </>
          ) : (
            t`The scored rows look like the ones that version ${drift.version} learned from.`
          )}{" "}
          <span className="text-muted-foreground">
            <Trans>
              {count(drift.rows.after)} rows of {moment(build.built_at)} against {count(drift.rows.before)} rows of{" "}
              {drift.trained_on.split("@")[0]}.
            </Trans>{" "}
            {!drift.checked && t`No check has chosen bounds, so these are the usual ones.`}{" "}
            {left > 0 &&
              plural(left, {
                one: "# column that the check leaves out moved further than its bound.",
                other: "# columns that the check leaves out moved further than their bounds.",
              })}
          </span>
        </p>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card className="overflow-hidden py-0">
          <DriftColumns columns={columns} picked={shown?.name ?? ""} onPick={setPicked} />
        </Card>
        {shown && <ColumnCard key={shown.name} column={shown} scored={scored} />}
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <PredictionCard drift={drift} scored={scored} />
        <DriftImportance columns={columns} />
      </div>
    </>
  );
}

function Dataset({ node, scored, picker }: { node: string; scored: Scored; picker: ReactNode }) {
  const { project, query } = useEnvironment();
  const [picked, setPicked] = useState("");
  const kept = buildsKept(scored.builds);
  const build = kept.find((item) => item.fingerprint === picked) ?? kept[0];
  const drift = useQuery({
    ...modelDriftGetOptions({
      path: { project, node, dataset: scored.node, fingerprint: build?.fingerprint ?? "" },
      query,
    }),
    enabled: build !== undefined,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  return (
    <div className="space-y-4">
      <Card className="gap-0 py-4">
        <CardHeader className="px-5">
          <CardTitle className="font-mono text-[0.9375rem]">{scored.node}</CardTitle>
          <CardDescription>
            {build ? (
              build.version ? (
                <Trans>
                  Built <Ago at={build.built_at} />, scored by version {build.version}
                </Trans>
              ) : (
                <Trans>
                  Built <Ago at={build.built_at} />
                </Trans>
              )
            ) : (
              t`No build of it is there any more`
            )}
          </CardDescription>
          <CardAction className={cn("flex flex-wrap justify-end gap-2", BELOW)}>
            {picker}
            {kept.length > 1 && (
              <Select value={build?.fingerprint ?? ""} onValueChange={setPicked}>
                <SelectTrigger size="sm" aria-label={t({ message: "Build", context: "noun" })}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {kept.map((item) => (
                    <SelectItem key={item.fingerprint} value={item.fingerprint}>
                      {moment(item.built_at)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </CardAction>
        </CardHeader>
        {!build && (
          <CardContent className="px-5 pt-3 text-sm">
            <Trans>Build the dataset to see its drift.</Trans>
          </CardContent>
        )}
      </Card>
      {build && (
        <Loaded query={drift}>
          {(found) => <Details key={build.fingerprint} drift={found} scored={scored} build={build} />}
        </Loaded>
      )}
    </div>
  );
}

/** Whether the rows that the model scores are still like the ones that it learned from. */
export function DriftTab({ node }: { node: string }) {
  const { project, query } = useEnvironment();
  const [picked, setPicked] = useState("");
  const datasets = useQuery(modelDriftListOptions({ path: { project, node }, query }));
  return (
    <Loaded query={datasets}>
      {({ datasets: found }) => {
        const scored =
          found.find((item) => item.node === picked) ?? found.find((item) => item.builds.length) ?? found[0];
        if (!scored?.builds.length && found.length < 2) {
          return (
            <EmptyState icon={ActivityIcon} title={t`Nothing has been scored yet`}>
              <Trans>
                Add a predict transform that reads this model, let the dataset that it writes keep a snapshot, and build
                it. Its rows are then compared with the ones that the model learned from.
              </Trans>
            </EmptyState>
          );
        }
        return (
          scored && (
            <Dataset
              key={scored.node}
              node={node}
              scored={scored}
              picker={
                found.length > 1 && (
                  <Select value={scored.node} onValueChange={setPicked}>
                    <SelectTrigger size="sm" aria-label={t`Dataset`} className="font-mono text-[0.8125rem]">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {found.map((item) => (
                        <SelectItem key={item.node} value={item.node} className="font-mono text-[0.8125rem]">
                          {item.node}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )
              }
            />
          )
        );
      }}
    </Loaded>
  );
}
