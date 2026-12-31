import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { GitCommitHorizontalIcon, XIcon } from "lucide-react";
import { Suspense, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { filesNewer, useFlowDocument } from "@/entities/flow";
import { useSession } from "@/entities/session";
import { commitListOptions, type FlowFileListOutput } from "@/shared/api";
import { Ago, IconButton, Name } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { DiffView } from "@/widgets/code-editor";

import { useTakeOver } from "../model/take-over";

/** Says above the canvas that somebody has saved a newer version, while there are edits that are not saved. */
export function NewerVersion({ newest }: { newest: FlowFileListOutput }) {
  const { path, branch } = useEnvironment();
  const { data: session } = useSession();
  const { base, commit } = useFlowDocument();
  const [closed, setClosed] = useState(false);
  const [looking, setLooking] = useState(false);
  const [file, setFile] = useState("");
  const take = useTakeOver();
  const { data } = useQuery({ ...commitListOptions({ path, query: { ref: newest.commit } }), staleTime: Infinity });
  if (closed) return null;
  const known = data?.commits ?? [];
  // The history goes back to the version that is being edited, unless that one is very old.
  const since = known.slice(
    0,
    Math.max(
      1,
      known.findIndex((item) => item.id === commit),
    ),
  );
  const [last] = since;
  const files = filesNewer(base, newest.files);
  const shown = files.find((item) => item.path === file) ?? files[0];
  const mine = last !== undefined && last.email === session?.user?.email;
  const who = last?.author ?? t`Somebody`;
  const takeOver = (
    <Button size="sm" disabled={take.isPending} onClick={() => take.mutate()}>
      <Trans>Take it into my edit</Trans>
    </Button>
  );
  return (
    <div
      role="status"
      className="on-bright flex min-h-12 shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b bg-info px-4 py-2 text-sm text-foreground"
    >
      <GitCommitHorizontalIcon className="size-4 shrink-0" />
      <span className="min-w-0 flex-1 basis-60">
        <b>
          {mine ? (
            <Trans>
              You saved a newer version of <Name>{branch}</Name>.
            </Trans>
          ) : (
            <Trans>
              {who} saved a newer version of <Name>{branch}</Name>.
            </Trans>
          )}
          {last && (
            <>
              {" "}
              (<Ago at={last.created_at} />)
            </>
          )}
        </b>{" "}
        <Trans>Your own edits are not saved yet, and stay as they are.</Trans>
      </span>
      <Button size="sm" variant="outline" onClick={() => setLooking(true)}>
        <Trans>See the change</Trans>
      </Button>
      {takeOver}
      <IconButton label={t`Later. Saving asks again if both sides changed a file`} onClick={() => setClosed(true)}>
        <XIcon />
      </IconButton>
      <Dialog open={looking && shown !== undefined} onOpenChange={setLooking}>
        <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>
              <Trans>
                Newer version of <Name>{branch}</Name>
              </Trans>
            </DialogTitle>
            <DialogDescription>
              <Trans>What changed since the version that you are editing.</Trans>
            </DialogDescription>
          </DialogHeader>
          <ul className="space-y-1 text-sm">
            {since.slice(0, 5).map((item) => (
              <li key={item.id} className="flex flex-wrap items-baseline gap-x-4">
                <span className="min-w-0 flex-1 basis-60 truncate">{item.message.split("\n")[0]}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {item.author}, <Ago at={item.created_at} />
                </span>
              </li>
            ))}
            {since.length > 5 && (
              <li className="text-xs text-muted-foreground">
                <Trans>And {since.length - 5} before them</Trans>
              </li>
            )}
          </ul>
          {files.length > 1 && (
            <ToggleGroup
              type="single"
              size="sm"
              variant="outline"
              className="max-w-full flex-wrap"
              value={shown?.path ?? ""}
              onValueChange={(value) => value && setFile(value)}
              aria-label={t`File`}
            >
              {files.map((item) => (
                <ToggleGroupItem key={item.path} value={item.path} className="font-mono text-xs">
                  {item.path}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          )}
          {shown && (
            <div className="overflow-hidden rounded-lg border">
              <div className="border-b bg-card px-4 py-2 font-mono text-xs text-muted-foreground">
                {shown.path}
                {shown.after === undefined && ", deleted"}
              </div>
              <Suspense fallback={<Skeleton className="m-4 h-64" />}>
                <DiffView path={shown.path} before={shown.before ?? ""} after={shown.after ?? ""} className="h-80" />
              </Suspense>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => setLooking(false)}>
              <Trans>Close</Trans>
            </Button>
            {takeOver}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
