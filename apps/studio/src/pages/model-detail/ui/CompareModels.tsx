import { t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { PlusIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  evaluationCompare,
  type EvaluationCompareOutput,
  nodeListOptions,
  type Version,
} from "@/shared/api";
import { Combobox, IconButton, Loading } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { type Curves, LINES, Lines, MOST_LINES, Plot, PLOTS } from "@/widgets/evaluation-report";

import { BELOW } from "../model/below";
import { MetricRow } from "./CompareTab";

type Side = { node: string; fingerprint: string; version: string };
const nameOf = ({ node, version }: Side) => `${node} v${version}`;

const RESIDUALS = {
  title: t`Spread of the residuals`,
  hint: t`Actual minus predicted. The narrower and the closer to 0, the better`,
  x: t`Residual`,
  y: t`Share of the rows`,
};

function Result({ answer, sides }: { answer: EvaluationCompareOutput; sides: Side[] }) {
  const [picked, setPicked] = useState("");
  const names = [...new Set(answer.models.flatMap(({ metrics }) => Object.keys(metrics)))];
  const curves = answer.models.map((model) => model.curves as Record<string, Curves>);
  const classes = [...new Set(curves.flatMap((found) => Object.keys(found)))];
  const chosen = classes.includes(picked) ? picked : (classes[0] ?? "");
  const pair = sides.length === 2;
  const plots = Object.entries({ ...PLOTS, residual_density: RESIDUALS }).flatMap(([name, plot]) => {
    const lines = Object.fromEntries(
      sides.flatMap((side, index) => {
        const points = curves[index]?.[chosen]?.[name];
        return points?.length ? [[nameOf(side), points]] : [];
      }),
    );
    return Object.keys(lines).length > 1 ? [{ name, plot, lines }] : [];
  });
  return (
    <>
      <Card className="overflow-hidden py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                <Trans>Measure</Trans>
              </TableHead>
              {sides.map((side, index) => (
                <TableHead key={side.fingerprint}>
                  <span className="flex items-center gap-2 font-mono text-[0.8125rem]">
                    <span
                      className="size-3 rounded-full border"
                      style={{ background: LINES[index]?.color }}
                      aria-hidden
                    />
                    {nameOf(side)}
                  </span>
                </TableHead>
              ))}
              {pair && (
                <TableHead className="text-right">
                  <Trans>Second against first</Trans>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {names.map((name) => (
              <MetricRow key={name} name={name} measured={answer.models} change={pair} />
            ))}
          </TableBody>
        </Table>
      </Card>
      <div className="space-y-4">
        {classes.length > 1 && (
          <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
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
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          {plots.map(({ name, plot: { title, hint, ...rest }, lines }) => (
            <Plot key={name} title={title} hint={hint}>
              <Lines curves={lines} {...rest} />
            </Plot>
          ))}
        </div>
      </div>
    </>
  );
}

type Props = { node: string; version: Version; versions: Version[] };

/** Several models on the very same rows. Unlike two evaluations, that says which one is better. */
export function CompareModels({ node, version, versions }: Props) {
  const { project, path, query } = useEnvironment();
  const [added, setAdded] = useState<Side[]>([]);
  const [picked, setPicked] = useState("");
  const nodes = useQuery(nodeListOptions({ path, query }));
  const own = (versions.length ? versions : [version]).map((item) => ({
    node,
    fingerprint: item.snapshot.fingerprint,
    version: item.version,
  }));
  const sides = [...own, ...added].slice(0, MOST_LINES);
  const others = (nodes.data?.nodes ?? []).flatMap(({ node: name, kind, snapshot, version: current }) =>
    kind === "model" && snapshot && !sides.some(({ fingerprint }) => fingerprint === snapshot.fingerprint)
      ? [{ node: name, fingerprint: snapshot.fingerprint, version: current }]
      : [],
  );
  const evaluation = version.evaluations.find((item) => item.fingerprint === picked) ?? version.evaluations[0];
  const body = { versions: sides.map(({ version: _, ...side }) => side) };
  const compared = useQuery({
    queryKey: ["compare", project, query.env, evaluation?.fingerprint, body],
    queryFn: async ({ signal }) =>
      (
        await evaluationCompare({
          path: { project, node: evaluation?.node ?? "", fingerprint: evaluation?.fingerprint ?? "" },
          query,
          body,
          signal,
          throwOnError: true,
        })
      ).data,
    enabled: evaluation !== undefined && sides.length > 1,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (!evaluation) return null;
  return (
    <div className="space-y-4">
      <Card className="gap-5 py-5">
        <CardHeader className="px-5">
          <CardTitle>
            <Trans>On the same rows</Trans>
          </CardTitle>
          <CardDescription>
            {compared.data
              ? t`Every model has just predicted the same ${count(compared.data.rows)} rows of ${compared.data.source}`
              : t`Every model predicts the rows of one evaluation, also a model that was never measured on them`}
          </CardDescription>
          {version.evaluations.length > 1 && (
            <CardAction className={BELOW}>
              <Select value={evaluation.fingerprint} onValueChange={setPicked}>
                <SelectTrigger size="sm" aria-label={t`Rows of the evaluation`} className="font-mono text-[0.8125rem]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {version.evaluations.map((item) => (
                    <SelectItem key={item.fingerprint} value={item.fingerprint} className="font-mono text-[0.8125rem]">
                      {item.node} · {item.fingerprint.slice(0, 6)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </CardAction>
          )}
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-2 px-5">
          {sides.map((side, index) => (
            <span
              key={side.fingerprint}
              className="flex h-9 items-center gap-2 rounded-md border bg-secondary-background px-3 font-mono text-[0.8125rem]"
            >
              <span className="size-3 rounded-full border" style={{ background: LINES[index]?.color }} aria-hidden />
              {nameOf(side)}
              {index >= own.length && (
                <IconButton
                  label={t`Leave out ${nameOf(side)}`}
                  size="icon-xs"
                  className="-mr-1.5"
                  onClick={() => setAdded(added.filter(({ fingerprint }) => fingerprint !== side.fingerprint))}
                >
                  <XIcon />
                </IconButton>
              )}
            </span>
          ))}
          {sides.length < MOST_LINES && others.length > 0 && (
            <Combobox
              label={t`Add a model`}
              className="w-56"
              value=""
              placeholder={t`Add a model…`}
              options={others.map((other) => ({
                value: other.node,
                hint: t`version ${other.version}`,
                icon: <PlusIcon className="size-3.5" />,
              }))}
              onChange={(name) => {
                const found = others.find((other) => other.node === name);
                if (found) setAdded([...added, found]);
              }}
            />
          )}
          {sides.length < 2 && (
            <span className="text-sm text-muted-foreground">
              {others.length
                ? t`Add a model that predicts the same, or tick versions in the list of versions.`
                : t`Tick versions in the list of versions, or train another model that predicts the same.`}
            </span>
          )}
          {sides.length > 1 && compared.isFetching && (
            <span className="text-sm text-muted-foreground">
              <Trans>
                <Plural value={sides.length} one="# model" other="# models" /> predict the rows…
              </Trans>
            </span>
          )}
          {compared.error && (
            <p className="w-full text-sm text-destructive-ink" role="alert">
              {errorText(compared.error)}
            </p>
          )}
        </CardContent>
      </Card>
      {compared.data ? <Result answer={compared.data} sides={sides} /> : compared.isFetching && <Loading rows={4} />}
    </div>
  );
}
