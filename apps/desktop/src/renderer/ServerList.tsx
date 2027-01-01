import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { XIcon } from "lucide-react";

type Props = { servers: string[]; open: string[]; opening: string | null; onOpen: (server: string) => void };

/** The servers that somebody has opened before. */
export const ServerList = ({ servers, open, opening, onOpen }: Props) => (
  <section className="w-full [-webkit-app-region:no-drag]">
    <h2 className="mb-2 text-sm font-bold">
      <Trans>Your servers</Trans>
    </h2>
    <ul className="divide-y rounded-lg border bg-card shadow-md">
      {servers.map((server) => {
        const { host } = new URL(server);
        return (
          <li key={server} className="flex items-center gap-2 py-2 pr-2 pl-4">
            <span className="min-w-0 flex-1 truncate text-sm font-semibold" title={server}>
              {host}
            </span>
            {opening === server && <Spinner />}
            <Button
              size="sm"
              variant="outline"
              disabled={opening !== null}
              aria-label={t`Open ${host}`}
              onClick={() => onOpen(server)}
            >
              <Trans>Open</Trans>
            </Button>
            <Button
              size="icon-sm"
              variant="ghost"
              disabled={opening !== null || open.includes(server)}
              title={open.includes(server) ? t`Close its window first` : undefined}
              aria-label={t`Forget ${host} and sign out`}
              onClick={() => window.connect.remove(server)}
            >
              <XIcon />
            </Button>
          </li>
        );
      })}
    </ul>
  </section>
);
