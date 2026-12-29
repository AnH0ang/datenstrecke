import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { PlugIcon, SearchIcon, Table2Icon } from "lucide-react";
import { useState } from "react";

import { labelsFit, TagLinks, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { flowName, NodeIcon, NodeTile, useCheck } from "@/entities/flow";
import { CheckBadge, reasonText } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import { nodeListOptions, type NodeState } from "@/shared/api";
import { Ago, EmptyState, Hint, Loaded, MarkdownLine, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { bytes, count, metric } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/shared/ui/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { LabelFilters } from "./LabelFilters";

/** The step that brings a dataset up to date: the transform that writes it, or its own read. */
const stepOf = (node: NodeState) => node.transform || node.node;
const measured = (node: NodeState) =>
  Object.entries(node.metrics)
    .slice(0, 3)
    .map(([name, value]) => `${name} ${metric(value)}`)
    .join(" · ");

export function DatasetListPage() {
  const { path, query, project, env } = useEnvironment();
  const nodes = useQuery(nodeListOptions({ path, query }));
  const check = useCheck();
  const [search, setSearch] = useState("");
  const [state, setState] = useState("all");
  const { owner, tag, trust } = useSearch({ from: "/_app/projects/$project/datasets/" });
  const navigate = useNavigate();
  const filter = { ...(owner ? { owner } : {}), ...(tag ? { tag } : {}), ...(trust ? { trust } : {}) };
  return (
    <Page>
      <PageHeader
        title={t`Datasets`}
        description={
          <Trans>
            Every dataset that holds rows or metrics in <Name>{env}</Name>. Search also finds columns.
          </Trans>
        }
        actions={<BuildButton label={t`Build all`} title={t`Everything that is stale`} />}
      />
      <Loaded query={nodes}>
        {({ nodes: all }) => {
          const datasets = all.filter(
            (node) => node.role === "dataset" && (node.kind === "table" || node.kind === "evaluation"),
          );
          if (!datasets.length)
            return (
              <EmptyState icon={Table2Icon} title={t`No datasets yet`}>
                <Trans>Every dataset of a flow that holds rows or metrics shows up here.</Trans>
              </EmptyState>
            );
          const typed = search.trim().toLowerCase();
          const step = (node: NodeState) => check.data?.steps[stepOf(node)];
          const shown = datasets
            .map((node) => ({
              node,
              hits: typed ? node.columns.filter((column) => column.toLowerCase().includes(typed)) : [],
            }))
            .filter(
              ({ node, hits }) =>
                !typed ||
                hits.length > 0 ||
                `${node.node} ${node.description} ${node.flow} ${node.transform} ${node.connection} ${node.owner} ${node.tags.join(" ")}`
                  .toLowerCase()
                  .includes(typed),
            )
            .filter(({ node }) => labelsFit(node, filter))
            .filter(
              ({ node }) =>
                state === "all" ||
                (state === "stale"
                  ? step(node)?.settled === false
                  : node.check_status === "failed" || node.check_status === "warned"),
            );
          const labelled = datasets.some((node) => node.owner || node.tags.length);
          return (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <InputGroup className="max-w-sm">
                  <InputGroupAddon>
                    <SearchIcon />
                  </InputGroupAddon>
                  <InputGroupInput
                    placeholder={t`Name, description, column or transform`}
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    aria-label={t`Search datasets`}
                  />
                </InputGroup>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  value={state}
                  onValueChange={(value) => value && setState(value)}
                >
                  <ToggleGroupItem value="all">
                    <Trans>All</Trans>
                  </ToggleGroupItem>
                  <ToggleGroupItem value="stale">
                    <Trans>Stale</Trans>
                  </ToggleGroupItem>
                  <ToggleGroupItem value="failing">
                    <Trans>Failing checks</Trans>
                  </ToggleGroupItem>
                </ToggleGroup>
                <LabelFilters
                  datasets={datasets}
                  filter={filter}
                  onFilter={(next) =>
                    void navigate({ to: ".", search: ({ env: kept }) => ({ ...(kept ? { env: kept } : {}), ...next }) })
                  }
                />
              </div>
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>
                        <Trans>Dataset</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Comes from</Trans>
                      </TableHead>
                      {labelled && (
                        <TableHead>
                          <Trans>Owner</Trans>
                        </TableHead>
                      )}
                      <TableHead>
                        <Trans>State</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Checks</Trans>
                      </TableHead>
                      <TableHead className="text-right">
                        <Trans>Rows</Trans>
                      </TableHead>
                      <TableHead className="text-right">
                        <Trans>Size</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Last build</Trans>
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {shown.map(({ node, hits }) => {
                      const current = step(node);
                      return (
                        <TableRow key={node.node} className="relative h-14">
                          <TableCell className="max-w-84">
                            <span className="flex items-center gap-2">
                              <NodeTile type={node.kind} className="size-6" />
                              <span className="min-w-0">
                                <span className="flex items-center gap-2">
                                  <Link
                                    to="/projects/$project/datasets/$node"
                                    params={{ project, node: node.node }}
                                    search={{ env }}
                                    className="truncate font-mono text-[0.8125rem] font-bold after:absolute after:inset-0 hover:underline"
                                  >
                                    {node.node}
                                  </Link>
                                  <span className="text-xs text-muted-foreground">{flowName(node.flow)}</span>
                                  <TrustBadge trust={node.trust} />
                                </span>
                                <span className="block truncate text-xs text-muted-foreground">
                                  {hits.length ? (
                                    t`Columns: ${hits.join(", ")}`
                                  ) : (
                                    <MarkdownLine text={node.description || measured(node)} />
                                  )}
                                </span>
                              </span>
                            </span>
                          </TableCell>
                          <TableCell className="max-w-56">
                            {node.transform ? (
                              <Hint text={t`Written by the ${node.type} transform ${node.transform}`}>
                                <Link
                                  to="/projects/$project"
                                  params={{ project }}
                                  search={{ env, node: node.transform }}
                                  className="relative flex items-center gap-1.5 font-mono text-[0.8125rem] hover:underline"
                                >
                                  <NodeIcon type={node.type} className="size-3.5 shrink-0" />
                                  <span className="truncate">{node.transform}</span>
                                </Link>
                              </Hint>
                            ) : node.connection ? (
                              <span className="flex items-center gap-1.5 text-muted-foreground">
                                <PlugIcon className="size-3.5 shrink-0" aria-hidden />
                                <span className="truncate">
                                  <Trans>
                                    read from <span className="font-mono text-[0.8125rem]">{node.connection}</span>
                                  </Trans>
                                </span>
                              </span>
                            ) : (
                              <span className="text-muted-foreground">
                                <Trans>typed into the flow</Trans>
                              </span>
                            )}
                            {node.transform && node.connection && (
                              <div className="truncate pl-5 text-xs text-muted-foreground">
                                <Trans>
                                  written to <span className="font-mono">{node.connection}</span>
                                </Trans>
                              </div>
                            )}
                          </TableCell>
                          {labelled && (
                            <TableCell className="max-w-44 min-w-34">
                              <span className="block truncate">{node.owner}</span>
                              <TagLinks project={project} env={env} tags={node.tags} />
                            </TableCell>
                          )}
                          <TableCell>
                            {!current ? (
                              <StatusBadge tone="neutral">
                                {node.snapshot ? t`Built` : node.transform ? t`Never built` : t`Read in place`}
                              </StatusBadge>
                            ) : current.action === "inline" ? (
                              <Hint
                                text={
                                  node.transform
                                    ? t`It keeps no snapshot. What reads it reads through it`
                                    : node.connection
                                      ? t`It is read from its connection each time and keeps no snapshot`
                                      : t`Its rows stand in the flow, so there is nothing to build`
                                }
                              >
                                <span className="relative">
                                  <StatusBadge tone="neutral">
                                    {node.transform
                                      ? t`Read through`
                                      : node.connection
                                        ? t`Read in place`
                                        : t`Typed in`}
                                  </StatusBadge>
                                </span>
                              </Hint>
                            ) : (
                              <Hint text={reasonText(current.reason)}>
                                <span className="relative">
                                  <StatusBadge
                                    tone={current.settled ? "success" : node.snapshot ? "warning" : "neutral"}
                                  >
                                    {current.settled ? t`Current` : node.snapshot ? t`Stale` : t`Never built`}
                                  </StatusBadge>
                                </span>
                              </Hint>
                            )}
                          </TableCell>
                          <TableCell>
                            {node.check_status === "none" ? (
                              <span className="text-muted-foreground">–</span>
                            ) : (
                              <CheckBadge status={node.check_status} />
                            )}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {node.snapshot?.rows !== undefined && node.snapshot?.rows !== null
                              ? count(node.snapshot.rows)
                              : "–"}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {node.snapshot ? bytes(node.snapshot.size) : "–"}
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            <Ago at={node.snapshot?.built_at} className="relative" />
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
                {!shown.length && (
                  <p className="py-12 text-center text-sm text-muted-foreground">
                    <Trans>Nothing matches</Trans>
                  </p>
                )}
              </Card>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
