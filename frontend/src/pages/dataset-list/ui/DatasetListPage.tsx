import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { SearchIcon, Table2Icon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { flowName, NodeIcon, useCheck } from "@/entities/flow";
import { CheckBadge } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import { nodeListOptions } from "@/shared/api";
import { Ago, EmptyState, Hint, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { bytes, count } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/shared/ui/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

export function DatasetListPage() {
  const { path, query, project, env } = useEnvironment();
  const nodes = useQuery(nodeListOptions({ path, query }));
  const check = useCheck();
  const [search, setSearch] = useState("");
  const [state, setState] = useState("all");
  return (
    <Page>
      <PageHeader
        title="Datasets"
        description={
          <>
            Every output of the project in <span className="font-mono">{env}</span>. Search also finds columns.
          </>
        }
        actions={<BuildButton label="Build all" title="Everything that is stale" />}
      />
      <Loaded query={nodes}>
        {({ nodes: all }) => {
          const datasets = all.filter((node) => node.kind === "dataset");
          if (!datasets.length)
            return (
              <EmptyState icon={Table2Icon} title="No datasets yet">
                Every node of a flow that gives rows shows up here.
              </EmptyState>
            );
          const typed = search.trim().toLowerCase();
          const step = (name: string) => check.data?.steps[name];
          const shown = datasets
            .map((node) => ({
              node,
              hits: typed ? node.columns.filter((column) => column.toLowerCase().includes(typed)) : [],
            }))
            .filter(
              ({ node, hits }) =>
                !typed ||
                hits.length > 0 ||
                `${node.node} ${node.description} ${node.flow}`.toLowerCase().includes(typed),
            )
            .filter(
              ({ node }) =>
                state === "all" ||
                (state === "stale"
                  ? step(node.node)?.settled === false
                  : node.check_status === "failed" || node.check_status === "warned"),
            );
          return (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <InputGroup className="max-w-sm">
                  <InputGroupAddon>
                    <SearchIcon />
                  </InputGroupAddon>
                  <InputGroupInput
                    placeholder="Name, description or column"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    aria-label="Search datasets"
                  />
                </InputGroup>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  size="sm"
                  value={state}
                  onValueChange={(value) => value && setState(value)}
                >
                  <ToggleGroupItem value="all">All</ToggleGroupItem>
                  <ToggleGroupItem value="stale">Stale</ToggleGroupItem>
                  <ToggleGroupItem value="failing">Failing checks</ToggleGroupItem>
                </ToggleGroup>
              </div>
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Dataset</TableHead>
                      <TableHead>State</TableHead>
                      <TableHead>Checks</TableHead>
                      <TableHead className="text-right">Rows</TableHead>
                      <TableHead className="text-right">Size</TableHead>
                      <TableHead>Last build</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {shown.map(({ node, hits }) => {
                      const current = step(node.node);
                      return (
                        <TableRow key={node.node} className="relative h-14">
                          <TableCell className="max-w-96">
                            <span className="flex items-center gap-2">
                              <NodeIcon type={node.type} className="size-4 shrink-0 text-muted-foreground" />
                              <Link
                                to="/projects/$project/datasets/$node"
                                params={{ project, node: node.node }}
                                search={{ env }}
                                className="truncate font-mono text-[13px] font-medium after:absolute after:inset-0 hover:underline"
                              >
                                {node.node}
                              </Link>
                              <span className="text-xs text-muted-foreground">{flowName(node.flow)}</span>
                            </span>
                            <div className="truncate text-xs text-muted-foreground">
                              {hits.length ? `Columns: ${hits.join(", ")}` : node.description}
                            </div>
                          </TableCell>
                          <TableCell>
                            {!current ? (
                              <StatusBadge tone="neutral">
                                {node.snapshot ? "Built" : node.type === "source" ? "Read in place" : "Never built"}
                              </StatusBadge>
                            ) : current.action === "inline" ? (
                              <StatusBadge tone="neutral">Read in place</StatusBadge>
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
                {!shown.length && <p className="py-12 text-center text-sm text-muted-foreground">Nothing matches</p>}
              </Card>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
