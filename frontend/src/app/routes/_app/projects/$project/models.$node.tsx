import { createFileRoute } from "@tanstack/react-router";

import { ModelDetailPage } from "@/pages/model-detail";

export const Route = createFileRoute("/_app/projects/$project/models/$node")({ component: ModelDetailPage });
