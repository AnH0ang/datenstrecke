import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { WorkflowIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, ProjectMarkdown } from "@/entities/flow";
import { flowFileListOptions, projectGetOptions } from "@/shared/api";
import { Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@/shared/ui/button";

import { CertifiedCard } from "./CertifiedCard";
import { FlowsCard } from "./FlowsCard";
import { ReadmeCard } from "./ReadmeCard";

/** The start of a project: what its README says, and the ways into it. */
export function ProjectOverviewPage() {
  const { project, env, path, branch } = useEnvironment();
  const { data: about } = useQuery(projectGetOptions({ path }));
  const flows = useQuery(flowFileListOptions({ path, query: { ref: branch } }));
  return (
    <Page>
      <PageHeader
        title={<span className="font-mono">{project}</span>}
        description={about?.description && <ProjectMarkdown text={about.description} />}
        actions={
          <Button asChild>
            <Link to="/projects/$project" params={{ project }} search={{ env }}>
              <WorkflowIcon /> <Trans>Open the flow</Trans>
            </Link>
          </Button>
        }
      />
      <Loaded query={flows}>
        {({ files }) => {
          const graph = graphDerive(Object.fromEntries(files.map((file) => [file.path, file.content])));
          return (
            <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
              <ReadmeCard />
              <div className="space-y-6">
                <FlowsCard graph={graph} />
                <CertifiedCard graph={graph} />
              </div>
            </div>
          );
        }}
      </Loaded>
    </Page>
  );
}
