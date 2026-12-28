import { createFileRoute } from "@tanstack/react-router";

import { labelSearchRead } from "@/entities/dataset";
import { DatasetListPage } from "@/pages/datasets/dataset-list";

export const Route = createFileRoute("/_app/projects/$project/datasets/")({
  validateSearch: labelSearchRead,
  component: DatasetListPage,
});
