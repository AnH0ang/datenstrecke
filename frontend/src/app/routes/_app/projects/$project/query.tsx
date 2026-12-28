import { createFileRoute } from "@tanstack/react-router";

import { QueryPage, type QuerySearch, querySearchRead } from "@/pages/datasets/query";

export const Route = createFileRoute("/_app/projects/$project/query")({
  validateSearch: (search): QuerySearch => querySearchRead(search),
  component: QueryPage,
});
