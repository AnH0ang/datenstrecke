import { createFileRoute } from "@tanstack/react-router";

import { DatasetDetailPage } from "@/pages/dataset-detail";

export const Route = createFileRoute("/_app/projects/$project/datasets/$node")({ component: DatasetDetailPage });
