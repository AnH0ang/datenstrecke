import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ArrowLeftIcon, ArrowRightIcon, ChevronsUpDownIcon, SearchIcon, ServerIcon } from "lucide-react";

import { useSession } from "@/entities/session";
import { useCommandRegistry } from "@/shared/lib/commands";
import { Button } from "@datenstrecke/ui/components/button";
import { Kbd } from "@datenstrecke/ui/components/kbd";

import { useSteps } from "../model/steps";

/**
 * The bar at the top of the desktop app, which moves the window. The buttons of the Mac stand at its left end. Before the
 * sign-in, it only says which server this is.
 */
export function TitleBar() {
  const { data: session } = useSession();
  const steps = useSteps();
  return (
    <div
      data-slot="title-bar"
      className="in-pixels fixed inset-x-0 top-0 z-20 grid h-(--title-bar) grid-cols-[1fr_minmax(0,24rem)_1fr] items-center gap-4 border-b bg-sidebar pr-3 pl-(--window-buttons) print:hidden"
    >
      <div className="flex gap-1">
        {session?.user && (
          <>
            <Button
              size="icon-xs"
              variant="ghost"
              aria-label={t`Back`}
              disabled={!steps.back}
              onClick={() => window.history.back()}
            >
              <ArrowLeftIcon />
            </Button>
            <Button
              size="icon-xs"
              variant="ghost"
              aria-label={t`Forward`}
              disabled={!steps.forward}
              onClick={() => window.history.forward()}
            >
              <ArrowRightIcon />
            </Button>
          </>
        )}
      </div>
      {session?.user ? (
        <Button
          size="xs"
          variant="outline"
          className="w-full justify-start font-medium text-muted-foreground"
          onClick={() => useCommandRegistry.getState().setOpen(true)}
        >
          <SearchIcon />
          <span className="flex-1 text-left">
            <Trans>Find…</Trans>
          </span>
          <Kbd className="h-4 border-0 bg-transparent">⌘K</Kbd>
        </Button>
      ) : (
        <span />
      )}
      <Button
        size="xs"
        variant="outline"
        className="max-w-full min-w-0 justify-self-end"
        aria-label={t`Switch server`}
        onClick={() => window.desktop?.servers()}
      >
        <ServerIcon />
        <span className="truncate">{window.location.host}</span>
        <ChevronsUpDownIcon className="opacity-50" />
      </Button>
    </div>
  );
}
