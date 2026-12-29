import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { PlugIcon, SearchIcon, Table2Icon } from "lucide-react";

import { AgeBadge, labelsFit, TagLinks, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { flowName, NodeIcon, NodeTile, useCheck } from "@/entities/flow";
import { CheckBadge } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import { nodeListOptions, type NodeState } from "@/shared/api";
import { Ago, EmptyState, Hint, Loaded, MarkdownLine, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { bytes, count, metric } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/shared/ui/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { type State, STATES, useDatasetSearch } from "../model/search";
import { LabelFilters } from "./LabelFilters";

/** Stands for no state, because a choice cannot be empty. */
const ALL = "all";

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
  const { text, setText, state, labels, set } = useDatasetSearch();
  return (
    <Page>
      <PageHeader
        title="Datasets"
        description={
          <>
            Every dataset that holds rows or metrics in <Name>{env}</Name>. Search also finds columns.
          </>
        }
        actions={<BuildButton label="Build all" title="Everything that is stale" />}
      />
      <Loaded query={nodes}>
        {({ nodes: all }) => {
          const datasets = all.filter(
            (node) => node.role === "dataset" && (node.kind === "table" || node.kind === "evaluation"),
          );
          if (!datasets.length)
            return (
              <EmptyState icon={Table2Icon} title="No datasets yet">
                Every dataset of a flow that holds rows or metrics shows up here.
              </EmptyState>
            );
          const typed = text.trim().toLowerCase();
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
                `${node.node} ${node.description} ${node.flow} ${node.transform} ${node.connection} ${node.dataset} ${node.owner} ${node.tags.join(" ")}`
                  .toLowerCase()
                  .includes(typed),
            )
            .filter(({ node }) => labelsFit(node, labels))
            .filter(
              ({ node }) =>
                !state ||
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
                    placeholder="Name, description, column or transform"
                    value={text}
                    onChange={(event) => setText(event.target.value)}
                    aria-label="Search datasets"
                  />
                </InputGroup>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  value={state ?? ALL}
                  onValueChange={(value) => value && set({ state: value === ALL ? undefined : (value as State) })}
                >
                  <ToggleGroupItem value={ALL}>All</ToggleGroupItem>
                  {Object.entries(STATES).map(([value, title]) => (
                    <ToggleGroupItem key={value} value={value}>
                      {title}
                    </ToggleGroupItem>
                  ))}
                </ToggleGroup>
                <LabelFilters
                  datasets={datasets}
                  filter={labels}
                  onFilter={(next) => set({ owner: undefined, tag: undefined, trust: undefined, ...next })}
                />
              </div>
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Dataset</TableHead>
                      <TableHead>Comes from</TableHead>
                      {labelled && <TableHead>Owner</TableHead>}
                      <TableHead>State</TableHead>
                      <TableHead>Checks</TableHead>
                      <TableHead className="text-right">Rows</TableHead>
                      <TableHead className="text-right">Size</TableHead>
                      <TableHead>Last build</TableHead>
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
                                    `Columns: ${hits.join(", ")}`
                                  ) : (
                                    <MarkdownLine text={node.description || measured(node)} />
                                  )}
                                </span>
                              </span>
                            </span>
                          </TableCell>
                          <TableCell className="max-w-56">
                            {node.transform ? (
                              <Hint text={`Written by the ${node.type} transform ${node.transform}`}>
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
                            ) : node.connection || node.dataset ? (
                              <span className="flex items-center gap-1.5 text-muted-foreground">
                                <PlugIcon className="size-3.5 shrink-0" aria-hidden />
                                <span className="truncate">
                                  read from{" "}
                                  <span className="font-mono text-[0.8125rem]">{node.connection || node.dataset}</span>
                                </span>
                              </span>
                            ) : (
                              <span className="text-muted-foreground">typed into the flow</span>
                            )}
                            {node.transform && node.connection && (
                              <div className="truncate pl-5 text-xs text-muted-foreground">
                                written to <span className="font-mono">{node.connection}</span>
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
                            <span className="flex flex-wrap gap-1.5">
                              {!current ? (
                                <StatusBadge tone="neutral">
                                  {node.snapshot ? "Built" : node.transform ? "Never built" : "Read in place"}
                                </StatusBadge>
                              ) : current.action === "inline" ? (
                                <Hint
                                  text={
                                    node.transform
                                      ? "It keeps no snapshot. What reads it reads through it"
                                      : node.connection || node.dataset
                                        ? `It is read from its ${node.dataset ? "project" : "connection"} each time and keeps no snapshot`
                                        : "Its rows stand in the flow, so there is nothing to build"
                                  }
                                >
                                  <span className="relative">
                                    <StatusBadge tone="neutral">
                                      {node.transform
                                        ? "Read through"
                                        : node.connection || node.dataset
                                          ? "Read in place"
                                          : "Typed in"}
                                    </StatusBadge>
                                  </span>
                                </Hint>
                              ) : (
                                <Hint text={current.reason}>
                                  <span className="relative">
                                    <StatusBadge
                                      tone={current.settled ? "success" : node.snapshot ? "warning" : "neutral"}
                                    >
                                      {current.settled ? "Current" : node.snapshot ? "Stale" : "Never built"}
                                    </StatusBadge>
                                  </span>
                                </Hint>
                              )}
                              <AgeBadge state={node} />
                            </span>
                          </TableCell>
                          <TableCell>
                            {node.check_status === "none" ? (
                              <span className="text-muted-foreground">–</span>
                            ) : (
                              <CheckBadge status={node.check_status} />
                            )}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {typeof (node.snapshot ?? node.origin)?.rows === "number"
                              ? count((node.snapshot ?? node.origin)?.rows ?? 0)
                              : "–"}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {node.snapshot ? bytes(node.snapshot.size) : "–"}
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            <Ago at={(node.snapshot ?? node.origin)?.built_at} className="relative" />
                            {node.max_age && <span className="block text-xs">at most {node.max_age} old</span>}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
                {!shown.length && <p className="py-12 text-center text-sm text-muted-foreground">Nothing matches</p>}
              </Card>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
