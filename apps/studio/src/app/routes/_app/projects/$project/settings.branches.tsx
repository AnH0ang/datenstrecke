import { createFileRoute } from "@tanstack/react-router";

import { BranchesSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/branches")({ component: BranchesSettings });
