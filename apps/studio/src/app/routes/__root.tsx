import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Link, Outlet } from "@tanstack/react-router";
import { CompassIcon } from "lucide-react";

import { EmptyState, ErrorState, Page } from "@/shared/kit";
import { useDark } from "@/shared/lib/appearance";
import { Button } from "@datenstrecke/ui/components/button";
import { Toaster } from "@datenstrecke/ui/components/sonner";

function Root() {
  const dark = useDark();
  return (
    <>
      <Outlet />
      <Toaster
        theme={dark ? "dark" : "light"}
        position="bottom-right"
        toastOptions={{ closeButtonAriaLabel: t`Close the message`, classNames: { closeButton: "size-6!" } }}
      />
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
        title={t`There is nothing at this address`}
        action={
          <Button asChild variant="outline">
            <Link to="/">
              <Trans>All projects</Trans>
            </Link>
          </Button>
        }
      />
    </Page>
  ),
});
