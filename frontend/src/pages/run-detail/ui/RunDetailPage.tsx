import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { cn } from "cn";
import { CircleStopIcon, DownloadIcon, PlayIcon, TriangleAlertIcon, WorkflowIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { NodeTile } from "@/entities/flow";
import { CheckList, ExecutionBadge, executionTone, isActive, RunBadge, runFetching } from "@/entities/run";
import { ApprovalCard } from "@/features/approval-decide";
import { BuildDialog, type BuildRequest } from "@/features/build-start";
import { errorText, type Execution, logList, runCancelMutation, runGetOptions, type RunGetOutput } from "@/shared/api";
import { ActionButton, Ago, Facts, Loaded, Page, PageHeader } from "@/shared/kit";
import { bytes, duration, moment, rows, shortHash } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";
import { Progress } from "@/shared/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { type CanvasCard, FlowCanvas } from "@/widgets/flow-canvas";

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

const quiet = (node: Execution) => node.status === "inlined" || node.status === "kept" || node.status === "reused";

function Detail({ run }: { run: RunGetOutput }) {
  const { project, env, path, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const active = isActive(run.status);
  const interesting =
    run.nodes.find((node) => node.status === "failed") ??
    run.nodes.find((node) => node.status === "running") ??
    run.nodes.findLast((node) => !quiet(node)) ??
    run.nodes.at(-1);
  const [picked, setPicked] = useState<string | null>(null);
  const [again, setAgain] = useState<BuildRequest | null>(null);
  const node = run.nodes.find((item) => item.node === picked) ?? interesting;
  const cancel = useMutation({
    ...runCancelMutation(),
    onSuccess: () => {
      toast.success("The run is being cancelled");
      void client.invalidateQueries({ queryKey: runGetOptions({ path: { project, run: run.id }, query }).queryKey });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const work = run.nodes.filter((item) => !quiet(item) || item.action === "build");
  const done = work.filter((item) => !["queued", "running", "waiting"].includes(item.status)).length;
  const waiting = run.approvals.filter((item) => item.status === "waiting");
  const failed = run.nodes.filter((item) => item.status === "failed");
  const checks = run.checks.filter((check) => check.node === node?.node);
  const download = async () => {
    if (!node) return;
    const { data } = await logList({
      path: { project, run: run.id },
      query: { ...query, node: node.node, after: 0 },
      throwOnError: true,
    });
    const url = URL.createObjectURL(new Blob([data.text], { type: "text/plain" }));
    Object.assign(document.createElement("a"), { href: url, download: `${run.id.slice(-6)}-${node.node}.log` }).click();
    URL.revokeObjectURL(url);
  };
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{run.id.slice(-6)}</span>}
        badges={<RunBadge status={run.status} waiting={waiting.length > 0} />}
        description={
          active
            ? `${done} of ${work.length} nodes done`
            : run.finished_at
              ? `Finished after ${duration(run.duration)}`
              : ""
        }
        actions={
          <>
            <Button variant="outline" size="sm" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env }}>
                <WorkflowIcon /> Open flow
              </Link>
            </Button>
            {active ? (
              <ActionButton
                variant="outline"
                size="sm"
                blocked={allowed("run:cancel")}
                disabled={cancel.isPending}
                onClick={() => cancel.mutate({ path: { ...path, run: run.id }, query })}
              >
                <CircleStopIcon /> Cancel run
              </ActionButton>
            ) : (
              <ActionButton size="sm" blocked={allowed("run:read")} onClick={() => setAgain({ targets: run.targets })}>
                <PlayIcon /> Build again
              </ActionButton>
            )}
          </>
        }
      />
      {active && <Progress value={work.length ? (done / work.length) * 100 : 5} aria-label="Nodes done" />}
      {run.error && (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>The run could not be planned</AlertTitle>
          <AlertDescription>{run.error}</AlertDescription>
        </Alert>
      )}
      {failed.length > 0 && !active && (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>{failed.map((item) => item.node).join(", ")} failed</AlertTitle>
          <AlertDescription>
            Fix it and build again. Finished nodes are reused, so the run goes on where it stopped.
          </AlertDescription>
        </Alert>
      )}
      {waiting.map((item) => (
        <ApprovalCard
          key={item.node}
          project={project}
          env={env}
          run={run.id}
          node={item.node}
          blocked={allowed("run:approve")}
        >
          <CheckList checks={run.checks.filter((check) => check.node === item.node && check.type !== "approval")} />
        </ApprovalCard>
      ))}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-6">
          <Card className="gap-3 py-5">
            <Tabs defaultValue="timeline">
              <CardHeader className="px-5">
                <CardTitle>Nodes</CardTitle>
                <CardAction>
                  <TabsList>
                    <TabsTrigger value="timeline">Timeline</TabsTrigger>
                    <TabsTrigger value="graph">Graph</TabsTrigger>
                  </TabsList>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <TabsContent value="timeline">
                  <NodeTimeline run={run} selected={node?.node} onSelect={setPicked} />
                </TabsContent>
                <TabsContent value="graph">
                  <RunGraph run={run} selected={node?.node} onSelect={setPicked} />
                </TabsContent>
              </CardContent>
            </Tabs>
          </Card>
          {node && (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle className="flex items-center gap-2">
                  <NodeTile type={node.type} className="size-6" />
                  <span className="font-mono text-[15px]">{node.node}</span>
                  <ExecutionBadge status={node.status} />
                </CardTitle>
                <CardAction>
                  <Button variant="ghost" size="sm" onClick={() => void download()}>
                    <DownloadIcon /> Log
                  </Button>
                </CardAction>
              </CardHeader>
              <CardContent className="space-y-4 px-5">
                <p className="text-sm text-muted-foreground">
                  {node.action === "build"
                    ? "Built"
                    : node.action === "reuse"
                      ? "Reused"
                      : node.action === "keep"
                        ? "Kept"
                        : "Read in place"}
                  : {node.reason}
                </p>
                {node.error && node.status !== "skipped" && (
                  <p className="text-sm text-destructive-ink" role="alert">
                    {node.error}
                  </p>
                )}
                {checks.length > 0 && <CheckList checks={checks} />}
                {!quiet(node) && (
                  <LogView key={node.node} run={run.id} node={node.node} live={node.status === "running"} />
                )}
              </CardContent>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>Run</CardTitle>
            </CardHeader>
            <CardContent className="px-5">
              <Facts
                items={{
                  "Started by": run.trigger ? `trigger ${run.trigger}` : run.starter,
                  Environment: <span className="font-mono text-[13px]">{env}</span>,
                  Commit: <span className="font-mono text-[13px]">{shortHash(run.commit)}</span>,
                  Targets: <span title={run.targets.join(", ")}>{run.targets.join(", ") || "everything stale"}</span>,
                  "Date of the run": run.run_date,
                  Started: <Ago at={run.started_at ?? run.created_at} />,
                  ...Object.fromEntries(Object.entries(run.params).map(([name, value]) => [name, String(value)])),
                  ...(run.force ? { Forced: "yes" } : {}),
                }}
              />
            </CardContent>
          </Card>
          {node && (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle className="truncate font-mono text-[15px]">{node.node}</CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                <Facts
                  items={{
                    Rows: rows(node.rows),
                    Duration: duration(node.duration),
                    Usually: duration(run.usual_durations[node.node]),
                    "Peak memory": bytes(node.peak_memory),
                    Attempts: String(node.attempts || "–"),
                    Fingerprint: <span className="font-mono text-[13px]">{node.fingerprint}</span>,
                    Finished: node.finished_at ? moment(node.finished_at) : "–",
                  }}
                />
              </CardContent>
            </Card>
          )}
          {run.approvals
            .filter((item) => item.decided_at)
            .map((item) => (
              <Card key={item.node} className="gap-2 px-5 py-5 text-sm">
                <CardTitle className="font-mono text-[15px]">{item.node}</CardTitle>
                <p className="text-muted-foreground">
                  {item.status} by {item.decided_by} <Ago at={item.decided_at} />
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

const BAR: Record<string, string> = {
  success: "bg-success",
  destructive: "bg-destructive",
  info: "bg-info",
  warning: "bg-warning",
  neutral: "bg-secondary-background",
};

function NodeTimeline({
  run,
  selected,
  onSelect,
}: {
  run: RunGetOutput;
  selected: string | undefined;
  onSelect: (node: string) => void;
}) {
  const times = run.nodes
    .flatMap((node) => [node.started_at, node.finished_at])
    .flatMap((time) => (time ? [Date.parse(time)] : []));
  const start = Math.min(...times, Date.parse(run.started_at ?? run.created_at));
  const end = Math.max(...times, isActive(run.status) ? Date.now() : 0, start + 1000);
  const shown = run.nodes.filter((node) => node.status !== "inlined");
  return (
    <ul>
      {shown.map((node) => {
        const from = node.started_at ? Date.parse(node.started_at) : null;
        const to = node.finished_at ? Date.parse(node.finished_at) : Date.now();
        return (
          <li key={node.node}>
            <button
              type="button"
              aria-current={node.node === selected}
              onClick={() => onSelect(node.node)}
              className="grid h-9 w-full grid-cols-[minmax(0,10rem)_5.5rem_minmax(0,1fr)_4rem] items-center gap-3 rounded-md px-2 text-left text-sm hover:bg-accent aria-[current=true]:on-main"
            >
              <span className="truncate font-mono text-[13px]">{node.node}</span>
              <span
                className={cn("text-xs", node.status === "failed" ? "text-destructive-ink" : "text-muted-foreground")}
              >
                {node.status}
              </span>
              <span className="relative h-3 rounded-full bg-muted">
                {from !== null && (
                  <span
                    className={cn("absolute inset-y-0 min-w-2.5 rounded-full border", BAR[executionTone(node.status)])}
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

function RunGraph({
  run,
  selected,
  onSelect,
}: {
  run: RunGetOutput;
  selected: string | undefined;
  onSelect: (node: string) => void;
}) {
  const cards = useMemo<CanvasCard[]>(
    () =>
      run.nodes
        .filter((node) => node.status !== "inlined")
        .map((node) => ({
          id: node.node,
          title: node.node,
          type: node.type,
          detail: [node.type, node.rows !== null ? rows(node.rows) : ""].filter(Boolean).join(" · "),
          state: node.status,
          tone: executionTone(node.status),
          reason: node.error || node.reason,
          outputs: [""],
        })),
    [run.nodes],
  );
  const known = new Set(cards.map((card) => card.id));
  const edges = run.nodes.flatMap((node) =>
    node.needs
      .filter((need) => known.has(need) && known.has(node.node))
      .map((need) => ({ source: need, output: "", target: node.node, local: need, active: node.status === "running" })),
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
