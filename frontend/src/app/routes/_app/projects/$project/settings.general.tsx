import { createFileRoute } from "@tanstack/react-router";

import { GeneralSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/general")({ component: GeneralSettings });
