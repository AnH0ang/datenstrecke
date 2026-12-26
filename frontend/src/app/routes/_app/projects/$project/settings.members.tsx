import { createFileRoute } from "@tanstack/react-router";

import { MembersSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/members")({ component: MembersSettings });
