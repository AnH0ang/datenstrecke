import { createFileRoute } from "@tanstack/react-router";

import { TriggersPage } from "@/pages/triggers";

export const Route = createFileRoute("/_app/projects/$project/triggers")({ component: TriggersPage });
