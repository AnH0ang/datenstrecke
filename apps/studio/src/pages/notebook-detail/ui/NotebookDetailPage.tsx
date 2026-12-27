import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { BookOpenIcon, CircleStopIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { errorText, notebookSessionGetOptions, notebookSessionStopMutation } from "@/shared/api";
import { EmptyState, ErrorState, Page, StatusBadge } from "@/shared/kit";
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
  const back = (
    <Button asChild variant="outline">
      <Link to="/projects/$project/notebooks" params={{ project }} search={{ env }}>
        All notebooks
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
          ? "Stopping, and committing what you changed…"
          : "Starting the notebook in the environment of the project…"}
      </div>
    );
  }
  if (data.status !== "running") {
    return (
      <Page>
        <EmptyState
          icon={BookOpenIcon}
          title={data.status === "failed" ? "The notebook did not start" : "The session has stopped"}
          action={back}
        >
          {data.error || (data.commit ? "Your changes are committed to the branch." : "Nothing was changed.")}
        </EmptyState>
      </Page>
    );
  }
  return (
    <>
      <HeaderActions>
        <span className="font-mono text-[13px]">{data.path}</span>
        <StatusBadge tone="success">Running</StatusBadge>
        {isMain && <StatusBadge tone="warning">Changes on main are not kept</StatusBadge>}
        <Button size="sm" variant="outline" onClick={() => stop.mutate({ path: { project, session }, query })}>
          <CircleStopIcon /> Stop session
        </Button>
      </HeaderActions>
      <iframe
        src={data.url}
        title={data.path}
        className="block h-full w-full border-0 bg-white"
        allow="clipboard-read; clipboard-write"
      />
    </>
  );
}
