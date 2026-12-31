import { createFileRoute } from "@tanstack/react-router";

import { ProjectOverviewPage } from "@/pages/project-overview";

export const Route = createFileRoute("/_app/projects/$project/overview")({ component: ProjectOverviewPage });
