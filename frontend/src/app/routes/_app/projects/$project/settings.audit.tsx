import { createFileRoute } from "@tanstack/react-router";

import { AuditSettings } from "@/pages/project-settings";

export const Route = createFileRoute("/_app/projects/$project/settings/audit")({ component: AuditSettings });
