import { createFileRoute } from "@tanstack/react-router";

import { DatasetListPage, datasetSearchRead } from "@/pages/datasets/dataset-list";

export const Route = createFileRoute("/_app/projects/$project/datasets/")({
  validateSearch: datasetSearchRead,
  component: DatasetListPage,
});
