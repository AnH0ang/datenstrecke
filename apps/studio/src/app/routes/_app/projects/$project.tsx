import { createFileRoute, Outlet, retainSearchParams } from "@tanstack/react-router";

type Search = { env?: string };

export const Route = createFileRoute("/_app/projects/$project")({
  // The environment is part of every address of a project and follows from page to page.
  validateSearch: (search): Search => (typeof search.env === "string" ? { env: search.env } : {}),
  search: { middlewares: [retainSearchParams<Search>(["env"])] },
  component: Outlet,
});
