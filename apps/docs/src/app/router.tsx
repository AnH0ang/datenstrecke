import { createRouter } from "@tanstack/react-router";
import { NotFound } from "@/shared/ui";

import { routeTree } from "./routeTree.gen";

export function getRouter() {
  return createRouter({
    routeTree,
    // GitHub Pages serves folders, and sends an address without the slash there.
    trailingSlash: "always",
    defaultPreload: "intent",
    scrollRestoration: true,
    defaultNotFoundComponent: NotFound,
  });
}
