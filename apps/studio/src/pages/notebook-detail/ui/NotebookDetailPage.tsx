import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { BookOpenIcon, CircleStopIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  notebookSessionGetOptions,
  notebookSessionOpenOptions,
  notebookSessionStopMutation,
} from "@/shared/api";
import { EmptyState, ErrorState, Loaded, Page, StatusBadge } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { HeaderActions } from "@/widgets/app-shell";

/** One notebook in a frame, so that the project's navigation and the branch stay around it. */
export function NotebookDetailPage() {
  const { session = "" } = useParams({ strict: false }) as { session?: string };
  const { project, query, env, isMain } = useEnvironment();
  const options = notebookSessionGetOptions({ path: { project, session }, query });
  const stop = useMutation({ ...notebookSessionStopMutation(), onError: (failure) => toast.error(errorText(failure)) });
  const stopping = stop.isPending || stop.isSuccess;
  const { data, error } = useQuery({
    ...options,
    refetchInterval: ({ state }) =>
      state.data?.status === "starting" || stopping ? 1000 : state.data?.status === "running" ? 5000 : false,
  });
  // The address can hold a ticket for a minute, so it is asked for once, right before the frame opens it.
  const place = useQuery({
    ...notebookSessionOpenOptions({ path: { project, session }, query }),
    enabled: data?.status === "running",
    staleTime: Infinity,
    gcTime: 0,
  });
  const back = (
    <Button asChild variant="outline">
      <Link to="/projects/$project/notebooks" params={{ project }} search={{ env }}>
        <Trans>All notebooks</Trans>
      </Link>
    </Button>
  );
  if (error) {
    return (
      <Page>
        <ErrorState error={error} />
      </Page>
    );
  }
  if (!data || data.status === "starting" || (stopping && data.status === "running")) {
    return (
      <div
        className="flex h-full flex-col items-center justify-center gap-3 text-sm text-muted-foreground"
        aria-live="polite"
      >
        <Spinner className="size-5" />{" "}
        {stopping
          ? t`Stopping, and committing what you changed…`
          : t`Starting the notebook in the environment of the project…`}
      </div>
    );
  }
  if (data.status !== "running") {
    return (
      <Page>
        <EmptyState
          icon={BookOpenIcon}
          title={data.status === "failed" ? t`The notebook did not start` : t`The session has stopped`}
          action={back}
        >
          {data.error || (data.commit ? t`Your changes are committed to the branch.` : t`Nothing was changed.`)}
        </EmptyState>
      </Page>
    );
  }
  return (
    <>
      <HeaderActions>
        <span className="font-mono text-[0.8125rem]">{data.path}</span>
        <StatusBadge tone="success">
          <Trans>Running</Trans>
        </StatusBadge>
        {isMain && (
          <StatusBadge tone="warning">
            <Trans>Changes on main are not kept</Trans>
          </StatusBadge>
        )}
        <Button size="sm" variant="outline" onClick={() => stop.mutate({ path: { project, session }, query })}>
          <CircleStopIcon /> <Trans>Stop session</Trans>
        </Button>
      </HeaderActions>
      <Loaded query={place}>
        {({ url }) => (
          <iframe
            src={url}
            title={data.path}
            className="block h-full w-full border-0 bg-background"
            allow="clipboard-read; clipboard-write"
          />
        )}
      </Loaded>
    </>
  );
}
