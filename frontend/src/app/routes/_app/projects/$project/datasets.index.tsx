import { createFileRoute } from "@tanstack/react-router";

import { DatasetListPage } from "@/pages/dataset-list";

export const Route = createFileRoute("/_app/projects/$project/datasets/")({ component: DatasetListPage });
