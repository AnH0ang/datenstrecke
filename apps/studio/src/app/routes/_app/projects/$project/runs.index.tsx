import { createFileRoute } from "@tanstack/react-router";

import { RunListPage, type RunSearch } from "@/pages/run-list";

export const Route = createFileRoute("/_app/projects/$project/runs/")({
  validateSearch: (search): RunSearch => {
    const found: RunSearch = {};
    if (typeof search.status === "string") found.status = search.status;
    if (search.starter === "person" || search.starter === "trigger") found.starter = search.starter;
    if (typeof search.node === "string") found.node = search.node;
    if (search.view === "timeline") found.view = search.view;
    return found;
  },
  component: RunListPage,
});
