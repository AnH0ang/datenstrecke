import { createFileRoute } from "@tanstack/react-router";

import { ParametersSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/parameters")({ component: ParametersSettings });
