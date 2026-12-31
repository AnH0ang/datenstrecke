import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { cn } from "cn";
import { CircleStopIcon, DownloadIcon, PlayIcon, TriangleAlertIcon, WorkflowIcon } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { NodeTile } from "@/entities/flow";
import {
  CheckList,
  ExecutionBadge,
  executionTone,
  isActive,
  isRead,
  reasonText,
  RunBadge,
  runFetching,
  stepEffect,
} from "@/entities/run";
import { ApprovalCard } from "@/features/approval-decide";
import { BuildDialog, type BuildRequest, requestAgain } from "@/features/build-start";
import { ExplainButton } from "@/features/run-explain";
import {
  errorText,
  type Execution,
  logList,
  nodeListOptions,
  runCancelMutation,
  runGetOptions,
  type RunGetOutput,
} from "@/shared/api";
import { word } from "@/shared/i18n";
import { ActionButton, Ago, Facts, Loaded, Page, PageHeader } from "@/shared/kit";
import { bytes, count, duration, moment, rows, shortHash } from "@/shared/lib/format";
import { capital } from "@/shared/lib/text";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Progress } from "@datenstrecke/ui/components/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { type CanvasCard, type CanvasEdge, FlowCanvas, PLAIN_PORTS } from "@/widgets/flow-canvas";

import { AssigneePicker } from "./AssigneePicker";
import { LogView } from "./LogView";

export function RunDetailPage() {
  const { run: id = "" } = useParams({ strict: false }) as { run?: string };
  const { project, query } = useEnvironment();
  const run = useQuery({
    ...runGetOptions({ path: { project, run: id }, query }),
    refetchInterval: ({ state }) => runFetching(state.data?.status),
  });
  return (
    <Page>
      <Loaded query={run}>{(data) => <Detail run={data} />}</Loaded>
    </Page>
  );
}

/** A run is made of steps: a transform with the datasets it writes, or a dataset that is read. */
const quiet = (step: Execution) => step.status === "inlined" || step.status === "kept" || step.status === "reused";
/** A step that is read is shown as the dataset it is. A transform is shown with its type. */
const tileOf = (step: Execution) => (isRead(step) ? "table" : step.type);
const did = (step: Execution) =>
  step.action === "build"
    ? isRead(step)
      ? t`Read`
      : t`Built`
    : step.action === "reuse"
      ? t`Reused`
      : step.action === "keep"
        ? t`Kept`
        : isRead(step)
          ? t`Read in place`
          : t`Read through`;

function Detail({ run }: { run: RunGetOutput }) {
  const { project, env, path, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const active = isActive(run.status);
  const interesting =
    run.nodes.find((step) => step.status === "failed") ??
    run.nodes.find((step) => step.status === "running") ??
    run.nodes.findLast((step) => !quiet(step)) ??
    run.nodes.at(-1);
  const [picked, setPicked] = useState<string | null>(null);
  const [again, setAgain] = useState<BuildRequest | null>(null);
  const step = run.nodes.find((item) => item.node === picked) ?? interesting;
  // A dataset that still exists has a page of its own.
  const { data: listed } = useQuery({ ...nodeListOptions({ path, query }), enabled: !allowed("dataset:read") });
  const kinds = new Map(
    (listed?.nodes ?? []).filter((item) => item.role === "dataset").map((item) => [item.node, item.kind]),
  );
  const cancel = useMutation({
    ...runCancelMutation(),
    onSuccess: () => {
      toast.success(t`The run is being cancelled`);
      void client.invalidateQueries({ queryKey: runGetOptions({ path: { project, run: run.id }, query }).queryKey });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const work = run.nodes.filter((item) => !quiet(item) || item.action === "build");
  const done = work.filter((item) => !["queued", "running", "waiting"].includes(item.status)).length;
  const waiting = run.approvals.filter((item) => item.status === "waiting");
  const failed = run.nodes.filter((item) => item.status === "failed");
  // Checks belong to the datasets that the step writes.
  const checked = (step?.outputs ?? [])
    .map((name) => ({ name, checks: run.checks.filter((check) => check.node === name) }))
    .filter((item) => item.checks.length > 0);
  const download = async () => {
    if (!step) return;
    const { data } = await logList({
      path: { project, run: run.id },
      query: { ...query, node: step.node, after: 0 },
      throwOnError: true,
    });
    const url = URL.createObjectURL(new Blob([data.text], { type: "text/plain" }));
    Object.assign(document.createElement("a"), { href: url, download: `${run.id.slice(-6)}-${step.node}.log` }).click();
    URL.revokeObjectURL(url);
  };
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{run.id.slice(-6)}</span>}
        badges={<RunBadge status={run.status} waiting={waiting.length > 0} />}
        description={
          active
            ? t`${done} of ${work.length} steps done`
            : run.finished_at
              ? t`Finished after ${duration(run.duration)}`
              : ""
        }
        actions={
          <>
            {run.problem && <AssigneePicker run={run} problem={run.problem} />}
            <Button variant="outline" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env }}>
                <WorkflowIcon /> <Trans>Open flow</Trans>
              </Link>
            </Button>
            {active ? (
              <ActionButton
                variant="outline"
                blocked={allowed("run:cancel")}
                disabled={cancel.isPending}
                onClick={() => cancel.mutate({ path: { ...path, run: run.id }, query })}
              >
                <CircleStopIcon /> <Trans>Cancel run</Trans>
              </ActionButton>
            ) : (
              <ActionButton blocked={allowed("run:read")} onClick={() => setAgain(requestAgain(run))}>
                <PlayIcon /> <Trans>Build again</Trans>
              </ActionButton>
            )}
          </>
        }
      />
      {active && <Progress value={work.length ? (done / work.length) * 100 : 5} aria-label={t`Steps done`} />}
      {run.error && (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>
            <Trans>The run could not be planned</Trans>
          </AlertTitle>
          <AlertDescription>
            {run.error}
            <div className="pt-2">
              <ExplainButton run={run.id} step="" />
            </div>
          </AlertDescription>
        </Alert>
      )}
      {failed.length > 0 && !active && (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>
            <Trans>{failed.map((item) => item.node).join(", ")} failed</Trans>
          </AlertTitle>
          <AlertDescription>
            <Trans>Fix it and build again. Finished steps are reused, so the run goes on where it stopped.</Trans>
            <div className="pt-2">
              <ExplainButton run={run.id} step={failed[0]?.node ?? ""} />
            </div>
          </AlertDescription>
        </Alert>
      )}
      {waiting.map((item) => {
        const checks = run.checks.filter((check) => check.node === item.node && check.type !== "approval");
        return (
          <ApprovalCard
            key={item.node}
            project={project}
            env={env}
            run={run.id}
            node={item.node}
            blocked={allowed("run:approve") ?? (run.refusal || undefined)}
          >
            {checks.length > 0 && <CheckList checks={checks} />}
          </ApprovalCard>
        );
      })}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-6">
          <Card className="py-5">
            <Tabs defaultValue="timeline" className="gap-4">
              <CardHeader className="px-5">
                <CardTitle>
                  <Trans>Steps</Trans>
                </CardTitle>
                <CardAction>
                  <TabsList>
                    <TabsTrigger value="timeline">
                      <Trans>Timeline</Trans>
                    </TabsTrigger>
                    <TabsTrigger value="graph">
                      <Trans>Graph</Trans>
                    </TabsTrigger>
                  </TabsList>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <TabsContent value="timeline">
                  <StepTimeline run={run} selected={step?.node} onSelect={setPicked} />
                </TabsContent>
                <TabsContent value="graph">
                  <RunGraph run={run} selected={step?.node} onSelect={setPicked} />
                </TabsContent>
              </CardContent>
            </Tabs>
          </Card>
          {step && (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle className="flex items-center gap-2">
                  <NodeTile type={tileOf(step)} className="size-6" />
                  <span className="font-mono text-[0.9375rem]">{step.node}</span>
                  <ExecutionBadge status={step.status} />
                </CardTitle>
                <CardAction>
                  <Button variant="outline" size="sm" onClick={() => void download()}>
                    <DownloadIcon /> <Trans>Log</Trans>
                  </Button>
                </CardAction>
              </CardHeader>
              <CardContent className="space-y-4 px-5">
                <p className="text-sm text-muted-foreground">
                  {did(step)}: {reasonText(step.reason)}
                </p>
                <p className="text-sm">
                  <span className="text-muted-foreground">
                    {isRead(step) ? t`A dataset that is read from its connection` : t`Writes`}{" "}
                  </span>
                  {!isRead(step) &&
                    step.outputs.map((name, index) => (
                      <Fragment key={name}>
                        {index > 0 && ", "}
                        <DataName project={project} env={env} name={name} kind={kinds.get(name)} />
                      </Fragment>
                    ))}
                </p>
                {step.error && step.status !== "skipped" && (
                  <div className="flex items-start justify-between gap-3">
                    <p className="min-w-0 text-sm wrap-break-word text-destructive-ink" role="alert">
                      {step.error}
                    </p>
                    {step.status === "failed" && <ExplainButton run={run.id} step={step.node} />}
                  </div>
                )}
                {checked.map(({ name, checks }) => (
                  <div key={name} className="space-y-3">
                    {name !== step.node && (
                      <h3 className="text-sm">
                        <span className="text-muted-foreground">
                          <Trans>Checks of</Trans>{" "}
                        </span>
                        <DataName project={project} env={env} name={name} kind={kinds.get(name)} />
                      </h3>
                    )}
                    <CheckList checks={checks} />
                  </div>
                ))}
                {!quiet(step) && (
                  <LogView key={step.node} run={run.id} node={step.node} live={step.status === "running"} />
                )}
              </CardContent>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                <Trans>Run</Trans>
              </CardTitle>
            </CardHeader>
            <CardContent className="px-5">
              <Facts
                items={{
                  [t`Started by`]: run.trigger ? t`trigger ${run.trigger}` : run.starter,
                  [t`Environment`]: <span className="font-mono text-[0.8125rem]">{env}</span>,
                  [t`Commit`]: <span className="font-mono text-[0.8125rem]">{shortHash(run.commit)}</span>,
                  [t`Targets`]: (
                    <span title={run.targets.join(", ")}>{run.targets.join(", ") || t`everything stale`}</span>
                  ),
                  [t`Date of the run`]: run.run_date,
                  [t`Started`]: <Ago at={run.started_at ?? run.created_at} />,
                  ...Object.fromEntries(Object.entries(run.params).map(([name, value]) => [name, String(value)])),
                  ...(run.force ? { [t`Forced`]: t`yes` } : {}),
                }}
              />
            </CardContent>
          </Card>
          {step && (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle className="truncate font-mono text-[0.9375rem]">{step.node}</CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                <Facts
                  items={{
                    [t`Rows`]: step.rows === null ? "–" : count(step.rows),
                    [t`Duration`]: duration(step.duration),
                    [t`Usually`]: duration(run.usual_durations[step.node]),
                    [t`Peak memory`]: bytes(step.peak_memory),
                    [t`Attempts`]: String(step.attempts || "–"),
                    [t`Fingerprint`]: <span className="font-mono text-[0.8125rem]">{step.fingerprint}</span>,
                    [t`Finished`]: step.finished_at ? moment(step.finished_at) : "–",
                  }}
                />
              </CardContent>
            </Card>
          )}
          {run.approvals
            .filter((item) => item.decided_at)
            .map((item) => (
              <Card key={item.node} className="gap-2 px-5 py-5 text-sm">
                <CardTitle className="font-mono text-[0.9375rem]">{item.node}</CardTitle>
                <p className="text-muted-foreground">
                  <Trans>
                    {capital(word(item.status))} by {item.decided_by} <Ago at={item.decided_at} />
                  </Trans>
                  {item.comment && `: “${item.comment}”`}
                </p>
              </Card>
            ))}
        </div>
      </div>
      <BuildDialog request={again} onClose={() => setAgain(null)} />
    </>
  );
}

/** The name of a dataset, with a link to its page while the dataset exists. */
function DataName({
  project,
  env,
  name,
  kind,
}: {
  project: string;
  env: string;
  name: string;
  kind: string | undefined;
}) {
  if (kind === undefined) return <span className="font-mono text-[0.8125rem]">{name}</span>;
  return (
    <Link
      to={kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node"}
      params={{ project, node: name }}
      search={{ env }}
      className="font-mono text-[0.8125rem] text-info-ink hover:underline"
    >
      {name}
    </Link>
  );
}

const BAR: Record<string, string> = {
  success: "bg-success",
  destructive: "bg-destructive",
  info: "bg-info",
  warning: "bg-warning",
  neutral: "bg-secondary-background",
};

/** When each step ran, with the datasets it wrote. */
function StepTimeline({
  run,
  selected,
  onSelect,
}: {
  run: RunGetOutput;
  selected: string | undefined;
  onSelect: (step: string) => void;
}) {
  const times = run.nodes
    .flatMap((step) => [step.started_at, step.finished_at])
    .flatMap((time) => (time ? [Date.parse(time)] : []));
  const start = Math.min(...times, Date.parse(run.started_at ?? run.created_at));
  const end = Math.max(...times, isActive(run.status) ? Date.now() : 0, start + 1000);
  const shown = run.nodes.filter((step) => step.status !== "inlined");
  return (
    <ul>
      {shown.map((step) => {
        const from = step.started_at ? Date.parse(step.started_at) : null;
        const to = step.finished_at ? Date.parse(step.finished_at) : Date.now();
        return (
          <li key={step.node}>
            <button
              type="button"
              aria-current={step.node === selected}
              onClick={() => onSelect(step.node)}
              className="grid min-h-11 w-full grid-cols-[minmax(0,13rem)_5.5rem_minmax(0,1fr)_4rem] items-center gap-3 rounded-md border border-transparent px-2 py-1 text-left text-sm hover:bg-accent aria-current:border-border aria-current:on-main"
            >
              <span className="min-w-0">
                <span className="block truncate font-mono text-[0.8125rem]">{step.node}</span>
                <span className="block truncate text-xs text-muted-foreground">{stepEffect(step)}</span>
              </span>
              <span
                className={cn("text-xs", step.status === "failed" ? "text-destructive-ink" : "text-muted-foreground")}
              >
                {capital(word(step.status))}
              </span>
              <span className="relative h-3 rounded-full bg-muted">
                {from !== null && (
                  <span
                    className={cn("absolute inset-y-0 min-w-2.5 rounded-full border", BAR[executionTone(step.status)])}
                    style={{
                      left: `${((from - start) / (end - start)) * 100}%`,
                      width: `${((to - from) / (end - start)) * 100}%`,
                    }}
                  />
                )}
              </span>
              <span className="text-right text-xs text-muted-foreground tabular-nums">
                {from !== null ? duration((to - from) / 1000) : ""}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** The steps and what each waited for. A transform is a round card, a dataset that is read a square one. */
function RunGraph({
  run,
  selected,
  onSelect,
}: {
  run: RunGetOutput;
  selected: string | undefined;
  onSelect: (step: string) => void;
}) {
  const cards = useMemo<CanvasCard[]>(
    () =>
      run.nodes
        .filter((step) => step.status !== "inlined")
        .map((step) => {
          const about = { id: step.node, title: step.node, state: word(step.status), tone: executionTone(step.status) };
          const counted = step.rows !== null ? rows(step.rows) : "";
          return isRead(step)
            ? {
                ...about,
                role: "dataset",
                type: "table",
                detail: [t`read from its connection`, counted].filter(Boolean).join(" · "),
                reason: step.error || reasonText(step.reason),
              }
            : {
                ...about,
                role: "transform",
                type: step.type,
                ...PLAIN_PORTS,
                detail: [step.outputs.join(", "), counted].filter(Boolean).join(" · "),
                reason: step.error || reasonText(step.reason),
              };
        }),
    [run.nodes],
  );
  const known = new Set(cards.map((card) => card.id));
  // Only a transform waits for other steps, so every wire ends in the one port of a transform.
  const edges: CanvasEdge[] = run.nodes.flatMap((step) =>
    step.needs
      .filter((need) => known.has(need) && known.has(step.node))
      .map((need) => ({
        source: need,
        target: step.node,
        port: "data",
        side: "in",
        active: step.status === "running",
      })),
  );
  return (
    <div className="h-96 overflow-hidden rounded-lg border">
      <FlowCanvas
        graphId={run.id}
        cards={cards}
        edges={edges}
        selected={selected ? [selected] : []}
        onSelect={(ids) => ids[0] && onSelect(ids[0])}
        minimap={false}
      />
    </div>
  );
}
