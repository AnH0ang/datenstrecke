import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import {
  BookOpenIcon,
  CheckIcon,
  DownloadIcon,
  PinIcon,
  Table2Icon,
  TriangleAlertIcon,
  WorkflowIcon,
} from "lucide-react";
import { useState } from "react";
import { Line, LineChart, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { NodeIcon, useCheck } from "@/entities/flow";
import { CheckBadge, CheckList } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import {
  type CheckResult,
  errorText,
  graphGetOptions,
  nodeGetOptions,
  type NodeGetOutput,
  notebookCreateMutation,
} from "@/shared/api";
import { ActionButton, Ago, EmptyState, Facts, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { bytes, count, duration, metric, moment, rows } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@/shared/ui/chart";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { PreviewPane } from "@/widgets/data-table";
import { type CanvasCard, FlowCanvas } from "@/widgets/flow-canvas";

import { Histogram } from "./Histogram";

export function DatasetDetailPage() {
  const { node = "" } = useParams({ strict: false }) as { node?: string };
  const { project, query } = useEnvironment();
  const found = useQuery(nodeGetOptions({ path: { project, node }, query }));
  return (
    <Page>
      <Loaded query={found}>{(data) => <Detail data={data} />}</Loaded>
    </Page>
  );
}

function Detail({ data }: { data: NodeGetOutput }) {
  const { project, env, branch, isMain, path, allowed } = useEnvironment();
  const navigate = useNavigate();
  const check = useCheck();
  const { state } = data;
  const step = check.data?.steps[state.node];
  const [output, setOutput] = useState(data.outputs[0]?.name ?? "");
  const [broken, setBroken] = useState<CheckResult | null>(null);
  const [tab, setTab] = useState("overview");
  const columns = data.columns[output] ?? [];
  const total = data.outputs.find((item) => item.name === output)?.rows ?? 0;
  const pinned = (state.checks ?? []).some((item) => item.type === "schema");
  const reference = output ? `${state.node}.${output}` : state.node;
  const explore = useMutation({
    ...notebookCreateMutation(),
    onSuccess: ({ path: created }) => {
      toast.success(`${created} is ready`);
      void navigate({ to: "/projects/$project/notebooks", params: { project }, search: { env } });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const singles = ["not_null", "unique", "expr", "accepted_values"];
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{state.node}</span>}
        badges={
          <>
            <Badge variant="secondary" className="gap-1.5 font-normal">
              <NodeIcon type={state.type} className="size-3" /> {state.type}
            </Badge>
            {step && step.action !== "inline" && (
              <StatusBadge tone={step.settled ? "success" : "warning"}>
                {step.settled ? "Current" : `Stale: ${step.reason}`}
              </StatusBadge>
            )}
          </>
        }
        description={state.description}
        actions={
          <>
            {data.outputs.length > 1 && (
              <Select value={output} onValueChange={setOutput}>
                <SelectTrigger size="sm" className="font-mono" aria-label="Output">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {data.outputs.map((item) => (
                    <SelectItem key={item.name} value={item.name} className="font-mono">
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <ActionButton
              variant="outline"
              size="sm"
              blocked={isMain ? "Notebooks are added on a branch" : allowed("code:write")}
              disabled={!state.snapshot || explore.isPending}
              onClick={() =>
                explore.mutate({
                  path,
                  body: { branch, name: `explore_${reference.replace(".", "_")}`, dataset: reference },
                })
              }
            >
              <BookOpenIcon /> Open in a notebook
            </ActionButton>
            {allowed("dataset:export") || !state.snapshot ? (
              <ActionButton variant="outline" size="sm" blocked={allowed("dataset:export") ?? "Nothing is built yet"}>
                <DownloadIcon /> Export
              </ActionButton>
            ) : (
              <Button variant="outline" size="sm" asChild>
                <a
                  href={`/api/v1/projects/${project}/nodes/${state.node}/data?${new URLSearchParams({ env, output }).toString()}`}
                  download
                >
                  <DownloadIcon /> Export
                </a>
              </Button>
            )}
            <Button variant="outline" size="sm" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env, flow: state.flow, node: state.node }}>
                <WorkflowIcon /> Open in flow
              </Link>
            </Button>
            <BuildButton targets={[state.node]} size="sm" />
          </>
        }
      />
      <Tabs value={tab} onValueChange={setTab} className="gap-6">
        <TabsList variant="line" className="max-w-full justify-start overflow-x-auto overflow-y-hidden">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="data">Data</TabsTrigger>
          <TabsTrigger value="checks">
            Checks{" "}
            {state.checks.length > 0 && <span className="text-xs text-muted-foreground">{state.checks.length}</span>}
          </TabsTrigger>
          <TabsTrigger value="history">Snapshots</TabsTrigger>
          <TabsTrigger value="lineage">Lineage</TabsTrigger>
        </TabsList>
        <TabsContent value="overview" className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          {columns.length ? (
            <Card className="gap-4 overflow-hidden pt-5 pb-0">
              <CardHeader className="px-5">
                <CardTitle>Schema</CardTitle>
                <CardDescription>
                  {count(columns.length)} columns. The statistics are exact and come from all {count(total)} rows.
                  {pinned && (
                    <span className="ml-2 inline-flex items-center gap-1">
                      <PinIcon className="size-3" /> pinned by a contract
                    </span>
                  )}
                </CardDescription>
              </CardHeader>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="pl-5">Column</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead className="text-right">Nulls</TableHead>
                    <TableHead className="text-right">Distinct</TableHead>
                    <TableHead>Range</TableHead>
                    <TableHead className="pr-5">Distribution</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {columns.map((column) => (
                    <TableRow key={column.name}>
                      <TableCell className="pl-5">
                        <div className="font-mono text-[13px]">{column.name}</div>
                        {data.described[column.name] && (
                          <div className="max-w-56 truncate text-xs text-muted-foreground">
                            {data.described[column.name]}
                          </div>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline" className="font-mono text-xs font-normal">
                          {column.type.split("(")[0]}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {column.nulls ? `${((column.nulls / Math.max(total, 1)) * 100).toFixed(1)}%` : "0%"}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {column.distinct === null ? "–" : count(column.distinct)}
                      </TableCell>
                      <TableCell className="max-w-44 truncate text-xs text-muted-foreground tabular-nums">
                        {column.min !== null && column.min !== undefined
                          ? `${shortValue(column.min)} … ${shortValue(column.max)}`
                          : ""}
                      </TableCell>
                      <TableCell className="pr-5">
                        <Histogram column={column} total={total} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState
              icon={Table2Icon}
              title={state.type === "source" ? "Read in place" : "Not built yet"}
              action={state.type !== "source" && <BuildButton targets={[state.node]} size="sm" />}
            >
              {state.type === "source"
                ? "Files are never copied, so there is no snapshot with statistics. The Data tab shows the first rows."
                : "Build it once to see its columns, statistics and history."}
            </EmptyState>
          )}
          <div className="space-y-6">
            {state.snapshot && (
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle>Current snapshot</CardTitle>
                </CardHeader>
                <CardContent className="px-5">
                  <Facts
                    items={{
                      Rows: count(state.snapshot.rows ?? 0),
                      Size: bytes(state.snapshot.size),
                      Built: <Ago at={state.snapshot.built_at} />,
                      Took: duration(state.snapshot.duration),
                      "Built in": <span className="font-mono text-[13px]">{state.snapshot.environment}</span>,
                      Fingerprint: <span className="font-mono text-[13px]">{state.snapshot.fingerprint}</span>,
                      ...(state.snapshot.run
                        ? {
                            Run: (
                              <Link
                                to="/projects/$project/runs/$run"
                                params={{ project, run: state.snapshot.run }}
                                search={{ env: state.snapshot.environment }}
                                className="font-mono text-[13px] underline underline-offset-4 hover:text-primary"
                              >
                                {state.snapshot.run.slice(-6)}
                              </Link>
                            ),
                          }
                        : {}),
                    }}
                  />
                </CardContent>
              </Card>
            )}
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle className="flex items-center justify-between">
                  Checks {state.checks.length > 0 && <CheckBadge status={state.check_status} />}
                </CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                {state.checks.length ? (
                  <CheckList checks={state.checks} />
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No checks. Add one on the node, so that bad data does not reach its readers.
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
        <TabsContent value="data">
          <Card className="h-[32rem] gap-0 overflow-hidden py-0">
            <PreviewPane
              key={broken ? broken.label : "data"}
              request={broken ? { node: state.node, violations: broken.index } : { node: state.node, output }}
              className="h-full"
              actions={
                broken && (
                  <Button size="xs" variant="outline" onClick={() => setBroken(null)}>
                    Show all rows
                  </Button>
                )
              }
            />
          </Card>
        </TabsContent>
        <TabsContent value="checks" className="space-y-6">
          {state.checks.length ? (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>Latest results</CardTitle>
                <CardDescription>Checks are edited on the node, and run on the full snapshot.</CardDescription>
              </CardHeader>
              <CardContent className="px-5">
                <CheckList
                  checks={state.checks}
                  action={(item) =>
                    item.status === "failed" &&
                    singles.includes(item.type) && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setBroken(item);
                          setTab("data");
                        }}
                      >
                        <TriangleAlertIcon /> Show the rows
                      </Button>
                    )
                  }
                />
              </CardContent>
            </Card>
          ) : (
            <EmptyState icon={CheckIcon} title="No checks yet">
              Open the node in the flow to add one.
            </EmptyState>
          )}
          <CheckHistory results={data.check_history} />
        </TabsContent>
        <TabsContent value="history">
          {data.history.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="pl-5">Fingerprint</TableHead>
                    <TableHead>Built</TableHead>
                    <TableHead>In</TableHead>
                    <TableHead className="text-right">Rows</TableHead>
                    <TableHead className="text-right">Size</TableHead>
                    <TableHead className="pr-5" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.history.map((snapshot) => (
                    <TableRow key={snapshot.fingerprint} className="h-11">
                      <TableCell className="pl-5 font-mono text-[13px]">{snapshot.fingerprint}</TableCell>
                      <TableCell className="text-muted-foreground">{moment(snapshot.built_at)}</TableCell>
                      <TableCell className="font-mono text-[13px]">{snapshot.environment}</TableCell>
                      <TableCell className="text-right tabular-nums">{rows(snapshot.rows)}</TableCell>
                      <TableCell className="text-right tabular-nums">{bytes(snapshot.size)}</TableCell>
                      <TableCell className="pr-5 text-right">
                        {snapshot.fingerprint === state.snapshot?.fingerprint && (
                          <StatusBadge tone="success">current</StatusBadge>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={Table2Icon} title="No snapshots yet" />
          )}
        </TabsContent>
        <TabsContent value="lineage">
          <Lineage data={data} />
        </TabsContent>
      </Tabs>
    </>
  );
}

const shortValue = (value: unknown) => (typeof value === "number" ? metricLike(value) : String(value).slice(0, 19));
const metricLike = (value: number) =>
  Number.isInteger(value) ? count(value) : Math.abs(value) >= 100 ? value.toFixed(1) : value.toPrecision(3);

/** The measured value of each check over time. */
function CheckHistory({ results }: { results: CheckResult[] }) {
  const series = [
    ...Map.groupBy(
      results.filter((item) => item.value !== null),
      (item) => item.label,
    ),
  ].filter(([, items]) => items.length > 1);
  if (!series.length) return null;
  const config = { value: { label: "Value", color: "var(--chart-2)" } } satisfies ChartConfig;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {series.map(([label, items]) => (
        <Card key={label} className="gap-3 py-5">
          <CardHeader className="px-5">
            <CardTitle className="truncate font-mono text-[13px]">{label}</CardTitle>
            <CardDescription>{metric(items.at(-1)?.value)} now</CardDescription>
          </CardHeader>
          <CardContent className="px-5">
            <ChartContainer config={config} className="aspect-auto h-28 w-full">
              <LineChart data={items.map((item) => ({ at: moment(item.created_at), value: item.value }))}>
                <XAxis dataKey="at" hide />
                <YAxis hide domain={["auto", "auto"]} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <Line
                  dataKey="value"
                  stroke="var(--color-value)"
                  strokeWidth={2}
                  dot={items.length < 20}
                  isAnimationActive={false}
                />
              </LineChart>
            </ChartContainer>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function Lineage({ data }: { data: NodeGetOutput }) {
  const { project, env, path, branch } = useEnvironment();
  const navigate = useNavigate();
  const { data: graph } = useQuery(graphGetOptions({ path, query: { ref: branch } }));
  const wanted = new Set([data.state.node, ...data.upstream, ...data.downstream]);
  const nodes = (graph?.nodes ?? []).filter((node) => wanted.has(node.node));
  const cards: CanvasCard[] = nodes.map((node) => ({
    id: node.node,
    title: node.node,
    type: node.type,
    detail: `${node.type} · ${node.flow.replace(/^flows\//, "").replace(/\.ya?ml$/, "")}`,
    state:
      node.node === data.state.node ? "This dataset" : data.upstream.includes(node.node) ? "Upstream" : "Downstream",
    tone: node.node === data.state.node ? "info" : "neutral",
    reason: node.description,
    outputs: [""],
  }));
  const edges = nodes.flatMap((node) =>
    node.needs
      .filter((need) => wanted.has(need))
      .map((need) => ({ source: need, output: "", target: node.node, local: need })),
  );
  return (
    <Card className="h-[28rem] overflow-hidden py-0">
      <FlowCanvas
        graphId={`lineage:${data.state.node}`}
        cards={cards}
        edges={edges}
        selected={[data.state.node]}
        minimap={false}
        onSelect={(ids) => {
          const next = nodes.find((node) => ids.includes(node.node) && node.node !== data.state.node);
          if (next && next.kind !== "receipt")
            void navigate({
              to: next.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node",
              params: { project, node: next.node },
              search: { env },
            });
        }}
      />
    </Card>
  );
}
