import { createFileRoute } from "@tanstack/react-router";

import { RunDetailPage } from "@/pages/run-detail";

export const Route = createFileRoute("/_app/projects/$project/runs/$run")({ component: RunDetailPage });
