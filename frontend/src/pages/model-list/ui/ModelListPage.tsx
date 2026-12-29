import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { BrainCircuitIcon } from "lucide-react";

import { AgeBadge, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { flowName, NodeTile, useCheck } from "@/entities/flow";
import { CheckBadge } from "@/entities/run";
import { BuildButton } from "@/features/build-start";
import { nodeListOptions } from "@/shared/api";
import { Ago, EmptyState, Hint, Loaded, MarkdownLine, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { metric } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

export function ModelListPage() {
  const { path, query, project, env } = useEnvironment();
  const nodes = useQuery(nodeListOptions({ path, query }));
  const check = useCheck();
  return (
    <Page>
      <PageHeader
        title="Models"
        description={
          <>
            The current version of every model in <Name>{env}</Name>. A model is trained only on request.
          </>
        }
      />
      <Loaded query={nodes}>
        {({ nodes: all }) => {
          const models = all.filter((node) => node.role === "dataset" && node.kind === "model");
          if (!models.length)
            return (
              <EmptyState icon={BrainCircuitIcon} title="No models yet">
                Add a train transform to a flow. Every build of the model that it writes becomes a version here.
              </EmptyState>
            );
          return (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Model</TableHead>
                    <TableHead>Current version</TableHead>
                    <TableHead>Main metric</TableHead>
                    <TableHead>Checks</TableHead>
                    <TableHead>Trained</TableHead>
                    <TableHead className="w-28" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {models.map((node) => {
                    const [name, value] = Object.entries(node.metrics)[0] ?? [];
                    // The step that trains it is the transform that writes it.
                    const step = check.data?.steps[node.transform || node.node];
                    const origin = node.transform
                      ? `Trained by ${node.transform} in the flow ${flowName(node.flow)}`
                      : flowName(node.flow);
                    return (
                      <TableRow key={node.node} className="relative h-14">
                        <TableCell>
                          <span className="flex items-center gap-2">
                            <NodeTile type={node.kind} className="size-6" />
                            <span className="min-w-0">
                              <Link
                                to="/projects/$project/models/$node"
                                params={{ project, node: node.node }}
                                search={{ env }}
                                className="font-mono text-[0.8125rem] font-bold after:absolute after:inset-0 hover:underline"
                              >
                                {node.node}
                              </Link>{" "}
                              <TrustBadge trust={node.trust} />
                              <span className="block text-xs text-muted-foreground">
                                <MarkdownLine text={node.description || origin} />
                              </span>
                            </span>
                          </span>
                        </TableCell>
                        <TableCell>
                          {node.version ? (
                            <span className="flex items-center gap-2">
                              Version {node.version}
                              <AgeBadge state={node} />
                              {step && !step.settled && (
                                <Hint text={`Its training data has moved on: ${step.reason}`}>
                                  <span className="relative">
                                    <StatusBadge tone="warning">Can be retrained</StatusBadge>
                                  </span>
                                </Hint>
                              )}
                            </span>
                          ) : (
                            <StatusBadge tone="neutral">Not trained</StatusBadge>
                          )}
                        </TableCell>
                        <TableCell className="tabular-nums">
                          {name ? (
                            <>
                              <span className="font-mono text-xs text-muted-foreground">{name}</span> {metric(value)}
                            </>
                          ) : (
                            "–"
                          )}
                        </TableCell>
                        <TableCell>
                          {node.check_status === "none" ? (
                            <span className="text-muted-foreground">–</span>
                          ) : (
                            <CheckBadge status={node.check_status} />
                          )}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          <Ago at={node.snapshot?.built_at} className="relative" />
                          {node.max_age && <span className="block text-xs">at most {node.max_age} old</span>}
                        </TableCell>
                        <TableCell className="relative z-10 text-right">
                          <BuildButton
                            targets={[node.node]}
                            label={node.version ? "Retrain" : "Train"}
                            size="sm"
                            variant="outline"
                          />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </Card>
          );
        }}
      </Loaded>
    </Page>
  );
}
