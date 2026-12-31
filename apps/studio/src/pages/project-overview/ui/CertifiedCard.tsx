import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";
import { type FlowGraph, NodeTile } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

/** The datasets that others can build on. */
export function CertifiedCard({ graph }: { graph: FlowGraph }) {
  const { project, env } = useEnvironment();
  const certified = graph.nodes.filter((node) => node.value.trust === "certified");
  if (!certified.length) return null;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Certified datasets</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>What others can build on</Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <ul className="space-y-3">
          {certified.map((node) => (
            <li key={node.name} className="flex items-center gap-2 text-sm">
              <NodeTile type={node.kind || "table"} className="size-6" />
              <span className="min-w-0">
                <Link
                  to={node.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node"}
                  params={{ project, node: node.name }}
                  search={{ env }}
                  className="block truncate font-mono text-[0.8125rem] font-bold hover:underline"
                >
                  {node.name}
                </Link>
                {textOf(node.value.owner) && (
                  <span className="block truncate text-xs text-muted-foreground">{textOf(node.value.owner)}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
