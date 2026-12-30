import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import {
  CalendarClockIcon,
  InfoIcon,
  MoreHorizontalIcon,
  PencilIcon,
  PlayIcon,
  PlusIcon,
  Trash2Icon,
  WebhookIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { RunBadge } from "@/entities/run";
import { useAllowed } from "@/entities/session";
import { useManifest } from "@/features/file-save";
import {
  errorText,
  graphGetOptions,
  runOwnListQueryKey,
  triggerListOptions,
  type TriggerListOutputTriggers,
  triggerPauseMutation,
  triggerRunMutation,
} from "@/shared/api";
import {
  ActionButton,
  Ago,
  Confirm,
  EmptyState,
  Hint,
  Loaded,
  Name,
  Page,
  PageHeader,
  StatusBadge,
} from "@/shared/kit";
import { moment } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Switch } from "@/shared/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

import { type Draft, draftOf, everyText, FRESH, startText, type Written } from "../model/draft";
import { TriggerSheet } from "./TriggerSheet";
import { WebhookDialog } from "./WebhookDialog";

export function TriggersPage() {
  const { path, project, branch, isMain, locked } = useEnvironment();
  const allowed = useAllowed(project, "prod");
  const client = useQueryClient();
  const navigate = useNavigate();
  const options = triggerListOptions({ path });
  const triggers = useQuery({ ...options, refetchInterval: 15_000 });
  const { data: graph } = useQuery(graphGetOptions({ path, query: { ref: branch } }));
  const manifest = useManifest();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [addressed, setAddressed] = useState<string | null>(null);
  const failed = (error: unknown) => toast.error(errorText(error));
  const pause = useMutation({
    ...triggerPauseMutation(),
    onSuccess: () => void client.invalidateQueries({ queryKey: options.queryKey }),
    onError: failed,
  });
  const run = useMutation({
    ...triggerRunMutation(),
    onSuccess: ({ id }) => {
      void client.invalidateQueries({ queryKey: runOwnListQueryKey() });
      void navigate({ to: "/projects/$project/runs/$run", params: { project, run: id }, search: { env: "prod" } });
    },
    onError: failed,
  });
  // What is written on the branch, next to what runs from main.
  const written = (manifest.value.triggers ?? {}) as Record<string, Written>;
  const edit = (name: string) => setDraft(draftOf(name, written[name] ?? {}));
  const create = (
    <ActionButton blocked={locked} onClick={() => setDraft(FRESH)}>
      <PlusIcon /> New trigger
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Triggers"
        description="What builds datasets in prod without a person: a schedule, new data, another trigger or a call. With nothing stale, nothing runs and no run is recorded."
        actions={create}
      />
      <Loaded query={triggers}>
        {({ triggers: live, online }) => {
          const drafts = isMain
            ? []
            : Object.keys(written).filter((name) => !live.some((trigger) => trigger.name === name));
          if (!live.length && !drafts.length) {
            return (
              <EmptyState icon={CalendarClockIcon} title="No triggers yet" action={create}>
                {isMain
                  ? "Switch to a branch to add one, then publish it."
                  : "Build scores every Monday, or as soon as a new file arrives."}
              </EmptyState>
            );
          }
          return (
            <>
              {!online && (
                <Alert>
                  <InfoIcon />
                  <AlertTitle>The scheduler cannot be reached</AlertTitle>
                  <AlertDescription>
                    Next runs are not shown, and pausing does not work until it is back.
                  </AlertDescription>
                </Alert>
              )}
              {live.length > 0 && live.every((trigger) => trigger.paused && !trigger.last_run) && (
                <Alert>
                  <InfoIcon />
                  <AlertTitle>No trigger is active yet</AlertTitle>
                  <AlertDescription>
                    The triggers of a new project are paused, so that nothing runs before you want it to. Switch on the
                    ones that you need.
                  </AlertDescription>
                </Alert>
              )}
              <Card data-guide="triggers" className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Trigger</TableHead>
                      <TableHead>Starts</TableHead>
                      <TableHead>Builds</TableHead>
                      <TableHead>Next run</TableHead>
                      <TableHead>Last run</TableHead>
                      <TableHead>Active</TableHead>
                      <TableHead className="w-24" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {live.map((trigger) => (
                      <TableRow key={trigger.name} className="h-14">
                        <TableCell className="font-mono text-[0.8125rem] font-bold">{trigger.name}</TableCell>
                        <TableCell className="whitespace-normal">
                          {startText(startedBy(trigger))}
                          <StartDetail trigger={trigger} />
                        </TableCell>
                        <TableCell className="max-w-48 truncate font-mono text-[0.8125rem]">
                          {trigger.build.join(", ")}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {trigger.paused
                            ? "Paused"
                            : trigger.next_run_at
                              ? `${trigger.watch ? "Looks " : ""}${moment(trigger.next_run_at)}`
                              : online && (trigger.cron || trigger.watch)
                                ? "Not scheduled. Pause and resume it"
                                : "–"}
                        </TableCell>
                        <TableCell>
                          {trigger.last_run ? (
                            <Link
                              to="/projects/$project/runs/$run"
                              params={{ project, run: trigger.last_run.id }}
                              search={{ env: "prod" }}
                              className="flex items-center gap-2"
                            >
                              <RunBadge status={trigger.last_run.status} />
                              <Ago at={trigger.last_run.created_at} className="text-xs text-muted-foreground" />
                            </Link>
                          ) : (
                            <span className="text-muted-foreground">Never</span>
                          )}
                        </TableCell>
                        <TableCell>
                          <Hint text={allowed("trigger:write") ?? (trigger.paused ? "Resume" : "Pause")}>
                            <span>
                              <Switch
                                checked={!trigger.paused}
                                disabled={Boolean(allowed("trigger:write")) || pause.isPending}
                                aria-label={`${trigger.name} is active`}
                                onCheckedChange={(on) =>
                                  pause.mutate({ path: { project, name: trigger.name }, body: { paused: !on } })
                                }
                              />
                            </span>
                          </Hint>
                        </TableCell>
                        <TableCell className="text-right">
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button variant="ghost" size="icon-sm" aria-label="Actions">
                                <MoreHorizontalIcon />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem
                                disabled={Boolean(allowed("flow:run"))}
                                onSelect={() =>
                                  run.mutate({ path: { project, name: trigger.name }, query: { env: "prod" } })
                                }
                              >
                                <PlayIcon /> Run now
                              </DropdownMenuItem>
                              {trigger.webhook && (
                                <DropdownMenuItem onSelect={() => setAddressed(trigger.name)}>
                                  <WebhookIcon /> Address
                                </DropdownMenuItem>
                              )}
                              <DropdownMenuItem disabled={Boolean(locked)} onSelect={() => edit(trigger.name)}>
                                <PencilIcon /> Edit{isMain && " on a branch"}
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                variant="destructive"
                                disabled={Boolean(locked) || !(trigger.name in written)}
                                onSelect={() => setDeleting(trigger.name)}
                              >
                                <Trash2Icon /> Delete
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </TableCell>
                      </TableRow>
                    ))}
                    {drafts.map((name) => (
                      <TableRow key={name} className="h-14">
                        <TableCell className="font-mono text-[0.8125rem] font-bold">{name}</TableCell>
                        <TableCell className="whitespace-normal">{startText(written[name] ?? {})}</TableCell>
                        <TableCell className="font-mono text-[0.8125rem]">{written[name]?.build?.join(", ")}</TableCell>
                        <TableCell colSpan={3}>
                          <StatusBadge tone="info">Starts after {branch} is published</StatusBadge>
                        </TableCell>
                        <TableCell className="text-right">
                          <Button variant="ghost" size="sm" onClick={() => edit(name)}>
                            Edit
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Card>
              {!isMain && (
                <p className="text-sm text-muted-foreground">
                  Changes to a trigger are saved on <Name>{branch}</Name> and take effect when you publish it. Pausing
                  takes effect at once.
                </p>
              )}
            </>
          );
        }}
      </Loaded>
      <TriggerSheet
        draft={draft}
        targets={(graph?.nodes ?? [])
          .filter((node) => node.role === "dataset")
          .map((node) => ({ name: node.node, kind: node.kind, read: node.type === "input" }))}
        onClose={() => setDraft(null)}
      />
      <WebhookDialog
        trigger={triggers.data?.triggers.find((trigger) => trigger.name === addressed)}
        blocked={allowed("trigger:write")}
        onClose={() => setAddressed(null)}
      />
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={`Delete the trigger ${deleting ?? ""}?`}
        description="It goes on running in prod until this branch is published."
        action="Delete on the branch"
        destructive
        onConfirm={() =>
          deleting &&
          manifest.change(`Delete the trigger ${deleting}`, (files) =>
            manifestSet(files, ["triggers", deleting], undefined),
          )
        }
      />
    </Page>
  );
}

/** A trigger of the server in the words of the manifest. */
const startedBy = ({ cron, watch, after, webhook }: TriggerListOutputTriggers): Written => ({
  cron,
  after,
  webhook,
  ...(watch
    ? { watch: { datasets: watch.datasets, connection: watch.connection ?? "", query: watch.query ?? "" } }
    : {}),
});

/** The second line below what starts a trigger: how it is written, how it goes, or what is missing. */
function StartDetail({ trigger }: { trigger: TriggerListOutputTriggers }) {
  const { cron, watch, webhook, webhook_address: address, timezone, looked_at, error } = trigger;
  if (error || (webhook && !address))
    return (
      <div className="mt-1" title={error}>
        <StatusBadge tone={error ? "destructive" : "warning"}>{error.slice(0, 80) || "No address yet"}</StatusBadge>
      </div>
    );
  return (
    <div className="text-xs text-muted-foreground">
      {cron && (
        <>
          <span className="font-mono">{cron}</span> · {timezone}
        </>
      )}
      {watch && (
        <>
          {everyText(watch.every)} ·{" "}
          {looked_at ? (
            <>
              looked <Ago at={looked_at} />
            </>
          ) : (
            "not looked yet"
          )}
        </>
      )}
      {address &&
        (address.used_at ? (
          <>
            Last call <Ago at={address.used_at} />
          </>
        ) : (
          "Never called"
        ))}
    </div>
  );
}
