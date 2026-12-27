import { createFileRoute } from "@tanstack/react-router";

import { QueryPage, type QuerySearch } from "@/pages/datasets/query";

export const Route = createFileRoute("/_app/projects/$project/query")({
  validateSearch: (search): QuerySearch => (typeof search.dataset === "string" ? { dataset: search.dataset } : {}),
  component: QueryPage,
});
