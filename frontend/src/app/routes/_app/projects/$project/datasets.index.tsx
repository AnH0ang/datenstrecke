import { createFileRoute } from "@tanstack/react-router";

import { DatasetListPage } from "@/pages/datasets/dataset-list";

export const Route = createFileRoute("/_app/projects/$project/datasets/")({ component: DatasetListPage });
