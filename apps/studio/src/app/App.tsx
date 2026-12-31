import { TooltipProvider } from "@datenstrecke/ui/components/tooltip";
import { LabelsContext } from "@datenstrecke/ui/labels";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createRouter, RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot, type RootOptions } from "react-dom/client";

import { isMissing, isSignedOut, sessionGetQueryKey } from "@/shared/api";
import { Loading, Page } from "@/shared/kit";
import { errorReport } from "@/shared/usage";

import { labels } from "./labels";
import "./messages";
import { routeTree } from "./routeTree.gen";

const queryClient: QueryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error) => {
      // A session that ended elsewhere leads back to the sign-in.
      if (isSignedOut(error)) void queryClient.invalidateQueries({ queryKey: sessionGetQueryKey() });
    },
  }),
  defaultOptions: {
    queries: { staleTime: 10_000, retry: (times, error) => times < 1 && !isSignedOut(error) && !isMissing(error) },
  },
});

const router = createRouter({
  routeTree,
  context: { queryClient },
  defaultOnCatch: errorReport,
  defaultPreload: "intent",
  defaultPendingMs: 300,
  defaultPendingComponent: () => (
    <Page>
      <Loading />
    </Page>
  ),
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

export function start(options: RootOptions) {
  const root = document.getElementById("root");
  if (!root) return;
  createRoot(root, options).render(
    <StrictMode>
      <I18nProvider i18n={i18n}>
        <QueryClientProvider client={queryClient}>
          <LabelsContext value={labels}>
            <TooltipProvider delayDuration={300}>
              <RouterProvider router={router} />
            </TooltipProvider>
          </LabelsContext>
        </QueryClientProvider>
      </I18nProvider>
    </StrictMode>,
  );
}
