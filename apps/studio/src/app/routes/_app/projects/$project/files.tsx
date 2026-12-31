import { createFileRoute } from "@tanstack/react-router";

import { FilesPage } from "@/pages/files";

export const Route = createFileRoute("/_app/projects/$project/files")({
  validateSearch: (search): { path?: string; line?: number } => ({
    ...(typeof search.path === "string" ? { path: search.path } : {}),
    ...(typeof search.line === "number" ? { line: search.line } : {}),
  }),
  component: FilesPage,
});
