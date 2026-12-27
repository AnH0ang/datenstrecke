import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { cn } from "cn";
import { BrainCircuitIcon, CodeIcon, ExternalLinkIcon, WorkflowIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { CheckList } from "@/entities/run";
import { useInstanceAllowed } from "@/entities/session";
import { BuildButton } from "@/features/build-start";
import { errorText, modelGetOptions, modelPointerMoveMutation, nodeListQueryKey, type Version } from "@/shared/api";
import {
  ActionButton,
  Ago,
  Confirm,
  EmptyState,
  Facts,
  Loaded,
  Name,
  Page,
  PageHeader,
  popAt,
  StatusBadge,
} from "@/shared/kit";
import { count, metric, moment, shortHash } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { Classes, type ClassScore, Curves, Importance, type Report } from "@/widgets/evaluation-report";

import { short } from "../model/search";
import { TrainingCode } from "./TrainingCode";
import { TrainingTab } from "./TrainingTab";

export function ModelDetailPage() {
  const { node = "" } = useParams({ strict: false }) as { node?: string };
  const { project, query } = useEnvironment();
  const model = useQuery(modelGetOptions({ path: { project, node }, query }));
  return (
    <Page>
      <Loaded query={model}>
        {({ versions }) =>
          versions.length ? (
            <Detail node={node} versions={versions} />
          ) : (
            <>
              <PageHeader title={<span className="font-mono">{node}</span>} />
              <EmptyState
                icon={BrainCircuitIcon}
                title="Not trained yet"
                action={<BuildButton targets={[node]} label="Train" />}
              >
                The first build trains version 1 and registers it in MLflow.
              </EmptyState>
            </>
          )
        }
      </Loaded>
    </Page>
  );
}

/** What a version is made of: the class of its estimator, the function that fitted it, or how many it combines. */
function madeOf({ estimators }: Version): string {
  if (estimators.length > 1) return `${estimators.length} estimators together`;
  return estimators[0]?.split(/[.:]/).at(-1) ?? "–";
}

const broken = (version: Version) =>
  version.checks.some((check) => check.status === "failed" && check.severity === "error");

function Detail({ node, versions }: { node: string; versions: Version[] }) {
  const { project, env, path, query, allowed } = useEnvironment();
  const instance = useInstanceAllowed();
  const client = useQueryClient();
  const current = versions.find((version) => version.environments.includes(env));
  const [picked, setPicked] = useState<string | null>(null);
  const [compared, setCompared] = useState<string[]>([]);
  const [moving, setMoving] = useState<Version | null>(null);
  const [reading, setReading] = useState(false);
  const shown = versions.find((version) => version.snapshot.fingerprint === picked) ?? current ?? versions[0];
  const move = useMutation({
    ...modelPointerMoveMutation(),
    onSuccess: async () => {
      toast.success(`Version ${moving?.version ?? ""} is now current in ${env}`, {
        description: "Scoring uses it from its next build on.",
      });
      setMoving(null);
      await Promise.all([
        client.invalidateQueries({ queryKey: modelGetOptions({ path: { project, node }, query }).queryKey }),
        client.invalidateQueries({ queryKey: nodeListQueryKey({ path, query }) }),
        client.invalidateQueries({ queryKey: ["check", project] }),
      ]);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  if (!shown) return null;
  const main = Object.keys(shown.metrics)[0] ?? "";
  const forward = (version: Version) => !current || Number(version.version) > Number(current.version);
  const evaluation = shown.evaluations[0];
  const pair = compared
    .map((id) => versions.find((version) => version.snapshot.fingerprint === id))
    .filter((version) => version !== undefined);
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{node}</span>}
        badges={
          current ? (
            <StatusBadge tone="success">{`${env}: version ${current.version}`}</StatusBadge>
          ) : (
            <StatusBadge tone="neutral">{`No version in ${env}`}</StatusBadge>
          )
        }
        description={
          <>
            Predicts <Name>{shown.target}</Name> from {count(shown.features.length)} features.{" "}
            {shown.task === "classification" ? "A classifier." : "A regressor."}
          </>
        }
        actions={
          <>
            {!instance("model:read") && (
              <Button variant="outline" asChild>
                <a href={`/mlflow/#/experiments?workspace=${project}`} target="_blank" rel="noreferrer">
                  <ExternalLinkIcon /> Open in MLflow
                </a>
              </Button>
            )}
            <Button variant="outline" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env, node }}>
                <WorkflowIcon /> Open in flow
              </Link>
            </Button>
            <BuildButton targets={[node]} label="Retrain" />
          </>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          [
            `${main}, validation`,
            metric(shown.metrics[main]),
            `Version ${shown.version}, on rows it did not learn from`,
          ],
          evaluation
            ? [`${main}, ${evaluation.node}`, metric(evaluation.metrics[main]), "On the held-out rows of the flow"]
            : ["Evaluation", "–", "Add an evaluate transform to measure it"],
          [
            "Checks",
            shown.checks.length
              ? `${shown.checks.filter((check) => check.status === "passed").length} of ${shown.checks.length}`
              : "None",
            broken(shown)
              ? "This version cannot be promoted"
              : shown.checks.length
                ? "passed"
                : "Add one to guard a promotion",
          ],
          ["Versions", count(versions.length), `Last trained ${moment(versions[0]?.snapshot.built_at ?? "")}`],
        ].map(([title, value, hint], index) => (
          <Card key={title} className={cn("on-bright gap-1 px-5 py-4", popAt(index))}>
            <span className="text-sm text-muted-foreground">{title}</span>
            <span className="text-3xl font-extrabold tracking-tight tabular-nums">{value}</span>
            <span className="text-xs text-muted-foreground">{hint}</span>
          </Card>
        ))}
      </div>
      <Tabs defaultValue="versions" className="gap-6">
        <TabsList variant="line" className="max-w-full justify-start overflow-x-auto overflow-y-hidden">
          <TabsTrigger value="versions">Versions</TabsTrigger>
          <TabsTrigger value="training">Training</TabsTrigger>
          <TabsTrigger value="evaluation">Evaluation</TabsTrigger>
          <TabsTrigger value="compare">
            Compare {pair.length === 2 && <span className="text-xs text-muted-foreground">2</span>}
          </TabsTrigger>
        </TabsList>
        <TabsContent value="versions" className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <Card className="self-start overflow-hidden py-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10" aria-label="Compare" />
                  <TableHead>Version</TableHead>
                  <TableHead>Used in</TableHead>
                  <TableHead>Estimator</TableHead>
                  <TableHead className="text-right font-mono text-[13px]">{main}</TableHead>
                  <TableHead>Trained</TableHead>
                  <TableHead className="w-28" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {versions.map((version) => {
                  const id = version.snapshot.fingerprint;
                  return (
                    <TableRow
                      key={id}
                      className={cn("h-14 cursor-pointer", version === shown && "on-main hover:bg-main")}
                      onClick={() => setPicked(id)}
                    >
                      <TableCell onClick={(event) => event.stopPropagation()}>
                        <Checkbox
                          aria-label={`Compare version ${version.version}`}
                          checked={compared.includes(id)}
                          onCheckedChange={(on) =>
                            setCompared(on ? [...compared, id].slice(-2) : compared.filter((item) => item !== id))
                          }
                        />
                      </TableCell>
                      <TableCell className="font-bold tabular-nums">{version.version}</TableCell>
                      <TableCell>
                        <span className="flex flex-wrap gap-1">
                          {version.environments.map((name) => (
                            <StatusBadge key={name} tone={name === "prod" ? "success" : "info"}>
                              <span className="font-mono">{name}</span>
                            </StatusBadge>
                          ))}
                          {broken(version) && <StatusBadge tone="destructive">Check failed</StatusBadge>}
                        </span>
                      </TableCell>
                      <TableCell className="max-w-48 truncate text-muted-foreground" title={madeOf(version)}>
                        {madeOf(version)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{metric(version.metrics[main])}</TableCell>
                      <TableCell className="text-muted-foreground">
                        <Ago at={version.snapshot.built_at} />
                      </TableCell>
                      <TableCell className="text-right" onClick={(event) => event.stopPropagation()}>
                        {version === current ? (
                          <StatusBadge tone="neutral">Current</StatusBadge>
                        ) : (
                          <ActionButton
                            size="sm"
                            variant={forward(version) ? "outline" : "ghost"}
                            blocked={broken(version) ? "It failed a check" : allowed("model:promote")}
                            onClick={() => setMoving(version)}
                          >
                            {forward(version) ? "Promote" : "Roll back"}
                          </ActionButton>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </Card>
          <div className="space-y-6">
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>Version {shown.version}</CardTitle>
                <CardDescription>What it was trained from</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 px-5">
                <Facts
                  items={{
                    "Training data": (
                      <span className="font-mono text-[13px]" title={shown.trained_on}>
                        {shown.trained_on.split("@")[0]}
                      </span>
                    ),
                    "Its fingerprint": <span className="font-mono text-[13px]">{shown.trained_on.split("@")[1]}</span>,
                    Commit: <span className="font-mono text-[13px]">{shortHash(shown.snapshot.commit) || "–"}</span>,
                    Lockfile: <span className="font-mono text-[13px]">{shown.lock || "–"}</span>,
                    Estimator: <span className="font-mono text-[13px]">{madeOf(shown)}</span>,
                    ...Object.fromEntries(Object.entries(shown.params).map(([name, value]) => [name, short(value)])),
                  }}
                />
                <div className="flex flex-wrap gap-1">
                  {shown.features.map((feature) => (
                    <Badge key={feature} variant="secondary" className="font-mono font-normal">
                      {feature}
                    </Badge>
                  ))}
                </div>
                {shown.estimators.length > 0 && (
                  <Button variant="outline" size="sm" className="w-full" onClick={() => setReading(true)}>
                    <CodeIcon /> Training code
                  </Button>
                )}
              </CardContent>
            </Card>
            {shown.checks.length > 0 && (
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle>Promotion gates</CardTitle>
                </CardHeader>
                <CardContent className="px-5">
                  <CheckList checks={shown.checks} />
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>
        <TabsContent value="training">
          <TrainingTab node={node} version={shown} />
        </TabsContent>
        <TabsContent value="evaluation" className="space-y-4">
          {evaluation?.report ? (
            <>
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle className="font-mono text-[15px]">{evaluation.node}</CardTitle>
                  <CardDescription>
                    Version {shown.version}, measured <Ago at={evaluation.built_at} />
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap gap-x-8 gap-y-3 px-5">
                  {Object.entries(evaluation.metrics).map(([name, value]) => (
                    <div key={name}>
                      <div className="font-mono text-xs text-muted-foreground">{name}</div>
                      <div className="text-lg font-bold tabular-nums">{metric(value)}</div>
                    </div>
                  ))}
                </CardContent>
              </Card>
              <Curves report={evaluation.report as Report} />
              {classesOf(evaluation.report).length > 0 && <Classes classes={classesOf(evaluation.report)} />}
            </>
          ) : (
            <EmptyState icon={BrainCircuitIcon} title={`Version ${shown.version} has no evaluation`}>
              Add an evaluate transform that reads this model, and build the evaluation that it writes.
            </EmptyState>
          )}
          {shown.importance.length > 0 && <Importance items={shown.importance as [string, number][]} />}
        </TabsContent>
        <TabsContent value="compare">
          {pair.length === 2 && pair[0] && pair[1] ? (
            <Compare a={pair[0]} b={pair[1]} />
          ) : (
            <EmptyState icon={BrainCircuitIcon} title="Tick two versions to compare them">
              Use the boxes in the list of versions.
            </EmptyState>
          )}
        </TabsContent>
      </Tabs>
      <TrainingCode key={shown.version} node={node} version={shown} open={reading} onOpenChange={setReading} />
      <Confirm
        open={moving !== null}
        onOpenChange={() => setMoving(null)}
        title={`${moving && forward(moving) ? "Promote" : "Roll back to"} version ${moving?.version ?? ""} in ${env}?`}
        description={`It replaces version ${current?.version ?? "–"}. What is scored with ${node} becomes stale and uses it from its next build on. Nothing is trained again.`}
        action={moving && forward(moving) ? "Promote" : "Roll back"}
        disabled={move.isPending}
        onConfirm={() =>
          moving && move.mutate({ path: { project, node }, query, body: { fingerprint: moving.snapshot.fingerprint } })
        }
      />
    </>
  );
}

/** An evaluation from before the scores per class were kept has none. */
const classesOf = (report: unknown) => (report as { classes?: ClassScore[] }).classes ?? [];

function Compare({ a, b }: { a: Version; b: Version }) {
  const [older, newer] = Number(a.version) < Number(b.version) ? [a, b] : [b, a];
  const metrics = [...new Set([...Object.keys(older.metrics), ...Object.keys(newer.metrics)])];
  const params = [...new Set([...Object.keys(older.params), ...Object.keys(newer.params)])];
  const facts: [string, string, string][] = [
    ["Training data", older.trained_on, newer.trained_on],
    ["Commit", shortHash(older.snapshot.commit), shortHash(newer.snapshot.commit)],
    ["Lockfile", older.lock, newer.lock],
    ["Estimator", madeOf(older), madeOf(newer)],
    ["Features", older.features.join(", "), newer.features.join(", ")],
    ...params.map((name): [string, string, string] => [
      name,
      textOf(older.params[name], "–"),
      textOf(newer.params[name], "–"),
    ]),
  ];
  return (
    <Card className="overflow-hidden py-0">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Measure</TableHead>
            <TableHead>Version {older.version}</TableHead>
            <TableHead>Version {newer.version}</TableHead>
            <TableHead className="text-right">Change</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {metrics.map((name) => {
            const change = (newer.metrics[name] ?? 0) - (older.metrics[name] ?? 0);
            const good = newer.minimized.includes(name) ? change < 0 : change > 0;
            return (
              <TableRow key={name}>
                <TableCell className="font-mono text-[13px]">{name}</TableCell>
                <TableCell className="tabular-nums">{metric(older.metrics[name])}</TableCell>
                <TableCell className="tabular-nums">{metric(newer.metrics[name])}</TableCell>
                <TableCell
                  className={cn(
                    "pr-5 text-right tabular-nums",
                    Math.abs(change) < 0.0005
                      ? "text-muted-foreground"
                      : good
                        ? "text-success-ink"
                        : "text-destructive-ink",
                  )}
                >
                  {change > 0 ? "+" : ""}
                  {change.toFixed(3)} {Math.abs(change) >= 0.0005 && (good ? "better" : "worse")}
                </TableCell>
              </TableRow>
            );
          })}
          {facts.map(([name, left, right]) => (
            <TableRow key={name}>
              <TableCell>{name}</TableCell>
              <TableCell className="max-w-64 truncate font-mono text-xs" title={left}>
                {left}
              </TableCell>
              <TableCell className="max-w-64 truncate font-mono text-xs" title={right}>
                {right}
              </TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">
                {left === right ? "same" : "changed"}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
