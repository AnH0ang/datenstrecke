import { plural } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";
import { type FlowGraph, flowName } from "@/entities/flow";
import { MarkdownLine } from "@/shared/kit";
import { Card, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

/** The flows of the project, each with what it is for. */
export function FlowsCard({ graph }: { graph: FlowGraph }) {
  const { project, env } = useEnvironment();
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Flows</Trans>
        </CardTitle>
      </CardHeader>
      <CardContent className="px-5">
        {graph.flows.length ? (
          <ul className="space-y-3">
            {graph.flows.map(({ file, description }) => (
              <li key={file} className="text-sm">
                <Link
                  to="/projects/$project"
                  params={{ project }}
                  search={{ env, flow: file }}
                  className="font-bold hover:underline"
                >
                  {flowName(file)}
                </Link>
                <p className="text-muted-foreground">
                  {description ? (
                    <MarkdownLine text={description} />
                  ) : (
                    plural(graph.nodes.filter((node) => node.file === file && node.role === "dataset").length, {
                      one: "# dataset",
                      other: "# datasets",
                    })
                  )}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">
            <Trans>No flows yet. Open the canvas to add the first one.</Trans>
          </p>
        )}
      </CardContent>
    </Card>
  );
}
