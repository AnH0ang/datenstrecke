import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Link, Outlet } from "@tanstack/react-router";
import { CompassIcon } from "lucide-react";

import { EmptyState, ErrorState, Page } from "@/shared/kit";
import { useTheme } from "@/shared/lib/theme";
import { Button } from "@/shared/ui/button";
import { Toaster } from "@/shared/ui/sonner";

function Root() {
  const { dark } = useTheme();
  return (
    <>
      <Outlet />
      <Toaster theme={dark ? "dark" : "light"} position="bottom-right" />
    </>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Root,
  errorComponent: ({ error, reset }) => (
    <Page>
      <ErrorState error={error} retry={reset} />
    </Page>
  ),
  notFoundComponent: () => (
    <Page>
      <EmptyState
        icon={CompassIcon}
        title="There is nothing at this address"
        action={
          <Button asChild variant="outline" size="sm">
            <Link to="/">All projects</Link>
          </Button>
        }
      />
    </Page>
  ),
});
