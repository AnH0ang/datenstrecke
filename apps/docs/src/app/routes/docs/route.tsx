import { createFileRoute, Outlet } from "@tanstack/react-router";

import { DocsFrame, pageTreeGet } from "@/pages/doc";

export const Route = createFileRoute("/docs")({
  loader: () => pageTreeGet(),
  // The navigation is the same on every page.
  staleTime: Infinity,
  component: () => (
    <DocsFrame data={Route.useLoaderData()}>
      <Outlet />
    </DocsFrame>
  ),
});
