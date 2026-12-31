import { createFileRoute } from "@tanstack/react-router";

import { ProjectListPage } from "@/pages/project-list";

type Search = { new?: boolean };

export const Route = createFileRoute("/_app/")({
  // Whether the dialog for a new project is open.
  validateSearch: (search): Search => (search.new === true ? { new: true } : {}),
  component: ProjectListPage,
});
