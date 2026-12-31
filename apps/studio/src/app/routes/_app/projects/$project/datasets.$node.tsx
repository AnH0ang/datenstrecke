import { createFileRoute } from "@tanstack/react-router";

import { DatasetDetailPage, type DatasetSearch, datasetSearchRead } from "@/pages/datasets/dataset-detail";

export const Route = createFileRoute("/_app/projects/$project/datasets/$node")({
  validateSearch: (search): DatasetSearch => datasetSearchRead(search),
  component: DatasetDetailPage,
});
