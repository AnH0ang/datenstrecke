import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import {
  BookOpenIcon,
  ChartColumnIcon,
  CheckIcon,
  DatabaseZapIcon,
  SigmaIcon,
  Table2Icon,
  TriangleAlertIcon,
  WorkflowIcon,
} from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { toast } from "sonner";

import { AgeBadge, columnKind, type Filter, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { flowName, nodeColor, NodeIcon, ProjectMarkdown, useCheck } from "@/entities/flow";
import { CheckBadge, CheckChart, CheckList, hasRows, reasonText, valueText } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import {
  type CheckMeasure,
  type CheckResult,
  errorText,
  nodeGetOptions,
  type NodeGetOutput,
  notebookCreateMutation,
  profileGetOptions,
  type SnapshotGetOutput,
} from "@/shared/api";
import { word } from "@/shared/i18n";
import { ActionButton, Ago, EmptyState, Facts, Loaded, Page, PageHeader, Problem, StatusBadge } from "@/shared/kit";
import { bytes, count, duration, metric, moment } from "@/shared/lib/format";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { ChartBuilder, specMissing, specPair, specStart, specTitle } from "@/widgets/chart-builder";
import { FilterBar, PreviewPane, RowsPane } from "@/widgets/data-table";
import { DeprecatedNote, LabelsCard } from "@/widgets/dataset-labels";
import { EvaluationReport, reportRead } from "@/widgets/evaluation-report";
import { AddToReport } from "@/widgets/report-add";

import type { DatasetSearch, Tab } from "../model/search";
import { ColumnSheet } from "./ColumnSheet";
import { Correlations } from "./Correlations";
import { ExportMenu } from "./ExportMenu";
import { Lineage } from "./Lineage";
import { OlderNote, OlderSnapshot } from "./OlderSnapshot";
import { SchemaCard } from "./SchemaCard";
import { SharingCard } from "./SharingCard";
import { SnapshotsTab } from "./SnapshotsTab";

const NO_FILTERS: Filter[] = [];

export function DatasetDetailPage() {
  const { node = "" } = useParams({ strict: false }) as { node?: string };
  const { project, query } = useEnvironment();
  const navigate = useNavigate();
  const { snapshot } = useSearch({ strict: false }) as DatasetSearch;
  const found = useQuery(nodeGetOptions({ path: { project, node }, query }));
  return (
    <Page>
      <Loaded query={found}>
        {(data) =>
          snapshot && snapshot !== data.state.snapshot?.fingerprint ? (
            <OlderSnapshot
              node={node}
              fingerprint={snapshot}
              onClose={() => void navigate({ to: ".", search: ({ snapshot: _, ...before }) => before })}
            >
              {(older) => <Detail key={older.fingerprint} data={data} older={older} />}
            </OlderSnapshot>
          ) : (
            <Detail key={data.state.node} data={data} />
          )
        }
      </Loaded>
    </Page>
  );
}

function Detail({ data, older }: { data: NodeGetOutput; older?: SnapshotGetOutput }) {
  const { project, env, branch, isMain, path, query, allowed } = useEnvironment();
  const navigate = useNavigate();
  const check = useCheck();
  const { state, place, files } = data;
  // What brings it up to date: the transform that writes it, or its own read from a connection.
  const step = check.data?.steps[state.transform || state.node];
  const [broken, setBroken] = useState<CheckResult | null>(null);
  const search = useSearch({ strict: false }) as DatasetSearch;
  const { tab = "overview", filters = NO_FILTERS } = search;
  /** What the page shows: the current snapshot, or an older one that somebody has opened. */
  const snapshot = older ?? state.snapshot;
  const old = older?.fingerprint ?? "";
  const show = (change: DatasetSearch) =>
    void navigate({
      to: ".",
      search: (before) => {
        const { snapshot: opened, column, ...rest } = { ...(before as DatasetSearch), ...change };
        // What is empty is left out of the address.
        return { ...rest, ...(opened ? { snapshot: opened } : {}), ...(column ? { column } : {}) };
      },
      replace: true,
    });
  const [profiled, setProfiled] = useState<string | null>(null);
  const [asked, setAsked] = useState(false);
  const version = snapshot?.fingerprint ?? "";
  // Without a snapshot, or with one from before some statistics, they are computed on request.
  const profile = useQuery({
    ...profileGetOptions({
      path: { ...path, node: state.node },
      query: { ...query, ...(old ? { snapshot: old } : {}) },
    }),
    enabled: asked,
    staleTime: Infinity,
    retry: false,
  });
  const columns = (asked && profile.data?.columns) || (older ?? data).columns;
  const total = (asked && profile.data?.rows) || (snapshot?.rows ?? state.origin?.rows ?? 0);
  const aged = columns.some((column) => columnKind(column.type) === "number" && column.zeros === null);
  // The check knows the columns of a dataset that is not built.
  const types = useMemo(
    () =>
      columns.length
        ? columns.map(({ name, type }) => ({ name, type }))
        : Object.entries(check.data?.schemas[state.node] ?? {}).map(([name, type]) => ({ name, type })),
    [columns, check.data, state.node],
  );
  const typeOf = (name: string) => types.find((column) => column.name === name) ?? { name, type: "" };
  const target = search.target ?? (types.some((column) => column.name === data.target) ? data.target : "");
  // A column with another value in every row, such as an id, tells nothing in a chart.
  const unique = new Set(columns.filter((column) => column.distinct === total).map((column) => column.name));
  const chart = search.chart ?? specStart(types.filter((column) => !unique.has(column.name))) ?? specStart(types);
  const pinned = (state.checks ?? []).some((item) => item.type === "schema");
  const evaluation = state.kind === "evaluation";
  // Without a snapshot there are no statistics: a file that is read in place, or a dataset that is read through.
  const unstored = step ? step.action === "inline" : !state.transform;
  /** Its rows stand in the flow. */
  const typed = !state.transform && !place;
  const origin: Record<string, ReactNode> = {
    ...(state.transform
      ? {
          [t`Written by`]: (
            <Link
              to="/projects/$project"
              params={{ project }}
              search={{ env, node: state.transform }}
              title={t`The ${state.type} transform ${state.transform}`}
              className="inline-flex max-w-full items-baseline gap-1.5 font-mono text-[0.8125rem] text-info-ink hover:underline"
            >
              <NodeIcon type={state.type} className="size-3.5 shrink-0 self-center" />
              <span className="truncate">{state.transform}</span>
            </Link>
          ),
        }
      : {}),
    ...(place
      ? {
          ...(place.connection
            ? {
                [place.written ? t`Written to` : t`Read from`]: (
                  <span className="font-mono text-[0.8125rem]">{place.connection}</span>
                ),
              }
            : {}),
          [state.dataset ? t`Read from` : t`Target`]:
            place.target === "query" ? (
              t`a query`
            ) : (
              <span className="font-mono text-[0.8125rem]" title={place.target}>
                {place.target}
              </span>
            ),
          ...(place.written ? { [t`Mode`]: place.mode } : {}),
        }
      : {}),
    // What is read in place is as old as it is there.
    ...(state.origin ? { [t({ message: "Built", context: "when" })]: <Ago at={state.origin.built_at} /> } : {}),
    [t`Flow`]: flowName(state.flow),
  };
  const explore = useMutation({
    ...notebookCreateMutation(),
    onSuccess: ({ path: created }) => {
      toast.success(t`${created} is ready`);
      void navigate({ to: "/projects/$project/notebooks", params: { project }, search: { env } });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{state.node}</span>}
        badges={
          <>
            <Badge className="on-bright gap-1.5" style={{ background: nodeColor(state.kind) }}>
              <NodeIcon type={state.kind} className="size-3" /> {word(state.kind)}
            </Badge>
            <TrustBadge trust={state.trust} />
            {older && <StatusBadge tone="info">{moment(older.built_at)}</StatusBadge>}
            {!older && step && step.action !== "inline" && (
              <StatusBadge tone={step.settled ? "success" : "warning"}>
                {step.settled ? t`Current` : t`Stale: ${reasonText(step.reason)}`}
              </StatusBadge>
            )}
            {!older && <AgeBadge state={state} />}
          </>
        }
        description={state.description && <ProjectMarkdown text={state.description} />}
        actions={
          <>
            {!older && (
              <ActionButton
                variant="outline"
                blocked={isMain ? t`Notebooks are added on a branch` : allowed("code:write")}
                disabled={!state.snapshot || explore.isPending}
                onClick={() =>
                  explore.mutate({ path, body: { branch, name: `explore_${state.node}`, dataset: state.node } })
                }
              >
                <BookOpenIcon /> <Trans>Open in a notebook</Trans>
              </ActionButton>
            )}
            {!evaluation && !older && (
              <Button variant="outline" asChild>
                <Link to="/projects/$project/query" params={{ project }} search={{ env, dataset: state.node }}>
                  <DatabaseZapIcon /> <Trans>Query</Trans>
                </Link>
              </Button>
            )}
            {!evaluation && <ExportMenu node={state.node} rows={snapshot?.rows ?? null} snapshot={old} />}
            <Button variant="outline" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env, flow: state.flow, node: state.node }}>
                <WorkflowIcon /> <Trans>Open in flow</Trans>
              </Link>
            </Button>
            {!older && <BuildButton targets={[state.node]} />}
          </>
        }
      />
      {older && <OlderNote snapshot={older} onClose={() => show({ snapshot: "" })} />}
      <DeprecatedNote state={state} />
      <Problem error={asked ? profile.error : null} blocked={undefined} />
      <ColumnSheet
        columns={columns}
        open={profiled}
        onOpen={setProfiled}
        described={data.described}
        total={total}
        onChart={(column) => {
          setProfiled(null);
          show({ tab: "charts", chart: specStart([column]) ?? { kind: "bar", x: column.name } });
        }}
        onFilter={(filter) => {
          setProfiled(null);
          setBroken(null);
          show({ tab: "data", filters: [...filters.filter((item) => item.column !== filter.column), filter] });
        }}
        onRelations={(column) => {
          setProfiled(null);
          show({ tab: "correlations", target: column.name });
        }}
        onLineage={
          older
            ? undefined
            : (column) => {
                setProfiled(null);
                show({ tab: "lineage", column: column.name });
              }
        }
      />
      <Tabs value={tab} onValueChange={(next) => show({ tab: next as Tab })} className="gap-6">
        <TabsList
          data-guide="dataset-tabs"
          variant="line"
          className="max-w-full justify-start overflow-x-auto overflow-y-hidden"
        >
          <TabsTrigger value="overview">
            <Trans>Overview</Trans>
          </TabsTrigger>
          {!evaluation && (
            <>
              <TabsTrigger value="data">
                <Trans>Data</Trans>
              </TabsTrigger>
              <TabsTrigger value="charts">
                <Trans>Charts</Trans>
              </TabsTrigger>
              <TabsTrigger value="correlations">
                <Trans>Correlations</Trans>
              </TabsTrigger>
            </>
          )}
          {!older && (
            <TabsTrigger value="checks">
              <Trans>Checks</Trans>{" "}
              {state.checks.length > 0 && <span className="text-xs text-muted-foreground">{state.checks.length}</span>}
            </TabsTrigger>
          )}
          <TabsTrigger value="history">
            <Trans>Snapshots</Trans>
          </TabsTrigger>
          {!older && (
            <TabsTrigger value="lineage">
              <Trans>Lineage</Trans>
            </TabsTrigger>
          )}
        </TabsList>
        <TabsContent value="overview" className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          {evaluation && state.snapshot ? (
            <div className="min-w-0 space-y-4">
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle>
                    <Trans>Metrics</Trans>
                  </CardTitle>
                  <CardDescription>
                    <Trans>Measured</Trans> <Ago at={state.snapshot.built_at} />
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap gap-x-8 gap-y-3 px-5">
                  {Object.entries(state.metrics).map(([name, value]) => (
                    <div key={name}>
                      <div className="font-mono text-xs text-muted-foreground">{name}</div>
                      <div className="text-lg font-bold tabular-nums">{metric(value)}</div>
                    </div>
                  ))}
                </CardContent>
              </Card>
              {data.report !== null && (
                <EvaluationReport
                  key={state.snapshot.fingerprint}
                  node={state.node}
                  fingerprint={state.snapshot.fingerprint}
                  report={reportRead(data.report)}
                  metrics={state.metrics}
                />
              )}
            </div>
          ) : columns.length ? (
            <SchemaCard
              columns={columns}
              described={data.described}
              total={total}
              pinned={pinned}
              onOpen={setProfiled}
              note={
                aged && (
                  <p className="text-sm text-muted-foreground">
                    <Trans>This snapshot is older than some of the statistics.</Trans>{" "}
                    <Button size="xs" variant="outline" disabled={profile.isFetching} onClick={() => setAsked(true)}>
                      {profile.isFetching && <Spinner />} <Trans>Compute them</Trans>
                    </Button>
                  </p>
                )
              }
            />
          ) : (
            <EmptyState
              icon={Table2Icon}
              title={
                !unstored
                  ? t`Not built yet`
                  : state.transform
                    ? t`Keeps no snapshot`
                    : typed
                      ? t`Typed in`
                      : t`Read in place`
              }
              action={
                unstored ? (
                  <Button variant="outline" disabled={profile.isFetching} onClick={() => setAsked(true)}>
                    {profile.isFetching ? <Spinner /> : <SigmaIcon />} <Trans>Compute statistics</Trans>
                  </Button>
                ) : (
                  <BuildButton targets={[state.node]} />
                )
              }
            >
              {unstored
                ? [
                    state.transform
                      ? t`What reads it reads through it, so there is no snapshot with statistics.`
                      : typed
                        ? t`Its rows stand in the flow, so there is no snapshot with statistics.`
                        : t`Files are never copied, so there is no snapshot with statistics.`,
                    t`They can be computed now, from all rows.`,
                  ].join(" ")
                : evaluation
                  ? t`Build it once to see its metrics, its report and its history.`
                  : t`Build it once to see its columns, statistics and history.`}
            </EmptyState>
          )}
          <div className="space-y-6">
            {snapshot && (
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle>{older ? t`This snapshot` : t`Current snapshot`}</CardTitle>
                </CardHeader>
                <CardContent className="px-5">
                  <Facts
                    items={{
                      ...(evaluation ? {} : { [t`Rows`]: count(snapshot.rows ?? 0) }),
                      [t`Size`]: bytes(snapshot.size),
                      [t`Built`]: <Ago at={snapshot.built_at} />,
                      [t`Took`]: duration(snapshot.duration),
                      ...(files && !older
                        ? { [t`Files`]: t`${count(files.read)} read, ${count(files.kept)} kept` }
                        : {}),
                      [t`Built in`]: <span className="font-mono text-[0.8125rem]">{snapshot.environment}</span>,
                      [t`Fingerprint`]: <span className="font-mono text-[0.8125rem]">{snapshot.fingerprint}</span>,
                      ...(snapshot.run
                        ? {
                            [t`Run`]: (
                              <Link
                                to="/projects/$project/runs/$run"
                                params={{ project, run: snapshot.run }}
                                search={{ env: snapshot.environment }}
                                className="font-mono text-[0.8125rem] text-info-ink hover:underline"
                              >
                                {snapshot.run.slice(-6)}
                              </Link>
                            ),
                          }
                        : {}),
                    }}
                  />
                </CardContent>
              </Card>
            )}
            <LabelsCard state={state} />
            <SharingCard state={state} readers={data.readers} />
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>
                  <Trans>Where it comes from</Trans>
                </CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                <Facts items={origin} />
              </CardContent>
            </Card>
            {!older && (
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle className="flex items-center justify-between">
                    <Trans>Checks</Trans> {state.checks.length > 0 && <CheckBadge status={state.check_status} />}
                  </CardTitle>
                </CardHeader>
                <CardContent className="px-5">
                  {state.checks.length ? (
                    <CheckList checks={state.checks} />
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      <Trans>No checks. Add one on the dataset, so that bad data does not reach what reads it.</Trans>
                    </p>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>
        <TabsContent value="data">
          <Card className="h-160 max-h-[80vh] gap-0 overflow-hidden py-0">
            {broken ? (
              <PreviewPane
                key={broken.label}
                request={{ node: state.node, violations: broken.index }}
                broken={broken.label}
                className="h-full"
                actions={
                  <Button size="xs" variant="outline" onClick={() => setBroken(null)}>
                    <Trans>Show all rows</Trans>
                  </Button>
                }
              />
            ) : (
              <RowsPane
                node={state.node}
                version={version}
                snapshot={old}
                columns={types}
                filters={filters}
                onFilters={(next) => show({ filters: next })}
                className="h-full"
              />
            )}
          </Card>
        </TabsContent>
        <TabsContent value="charts">
          <Card className="gap-0 overflow-hidden py-0">
            {chart ? (
              <>
                <FilterBar filters={filters} onChange={(next) => show({ filters: next })} columns={types} />
                <ChartBuilder
                  source={{ node: state.node, snapshot: old }}
                  version={version}
                  columns={types}
                  filters={filters}
                  spec={chart}
                  onSpec={(next) => show({ chart: next })}
                  actions={
                    // A report shows what is current, and never an older snapshot.
                    !older && (
                      <AddToReport
                        item={{ type: "chart", dataset: state.node, filters, ...chart }}
                        title={specTitle(chart)}
                        disabled={specMissing(chart) !== null}
                      />
                    )
                  }
                />
              </>
            ) : (
              <EmptyState icon={ChartColumnIcon} title={t`No columns to draw yet`} className="border-0">
                <Trans>Build the dataset once, or compute its statistics on the Overview tab.</Trans>
              </EmptyState>
            )}
          </Card>
        </TabsContent>
        <TabsContent value="correlations">
          <Correlations
            node={state.node}
            snapshot={old}
            columns={types}
            target={target}
            onTarget={(next) => show({ target: next })}
            onPair={(a, b) => show({ tab: "charts", chart: specPair(typeOf(a), typeOf(b)) })}
          />
        </TabsContent>
        <TabsContent value="checks" data-guide="dataset-checks" className="space-y-6">
          {state.checks.length ? (
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>
                  <Trans>Latest results</Trans>
                </CardTitle>
                <CardDescription>
                  <Trans>Checks are edited on the dataset, and run on the full snapshot.</Trans>
                </CardDescription>
              </CardHeader>
              <CardContent className="px-5">
                <CheckList
                  checks={state.checks}
                  action={(item) =>
                    hasRows(item) && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setBroken(item);
                          show({ tab: "data" });
                        }}
                      >
                        <TriangleAlertIcon /> <Trans>Show the rows</Trans>
                      </Button>
                    )
                  }
                />
              </CardContent>
            </Card>
          ) : (
            <EmptyState icon={CheckIcon} title={t`No checks yet`}>
              <Trans>Open the dataset in the flow to add one.</Trans>
            </EmptyState>
          )}
          <CheckHistory results={data.check_history} />
        </TabsContent>
        <TabsContent value="history">
          <SnapshotsTab data={data} opened={version} onOpen={(next) => show({ snapshot: next, tab: "overview" })} />
        </TabsContent>
        <TabsContent value="lineage">
          <Lineage
            data={data}
            columns={types}
            column={search.column ?? ""}
            onColumn={(next) => show({ column: next })}
          />
        </TabsContent>
      </Tabs>
    </>
  );
}

/** The measured value of each check over time. */
function CheckHistory({ results }: { results: CheckMeasure[] }) {
  const series = [
    ...Map.groupBy(
      results.filter((item) => item.value !== null),
      (item) => item.label,
    ),
  ].filter(([, items]) => items.length > 1);
  if (!series.length) return null;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {series.map(([label, items]) => (
        <Card key={label} className="gap-4 py-5">
          <CardHeader className="px-5">
            <CardTitle className="truncate font-mono text-[0.9375rem]">{label}</CardTitle>
            <CardDescription>
              <Trans>{valueText(items.at(-1))} now</Trans>
            </CardDescription>
          </CardHeader>
          <CardContent className="px-5">
            <CheckChart results={items} className="h-28" />
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
