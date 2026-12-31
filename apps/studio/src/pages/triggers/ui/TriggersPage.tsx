import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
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
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Switch } from "@datenstrecke/ui/components/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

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
      <PlusIcon /> <Trans>New trigger</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Triggers`}
        description={t`What builds datasets in prod without a person: a schedule, new data, another trigger or a call. With nothing stale, nothing runs and no run is recorded.`}
        actions={create}
      />
      <Loaded query={triggers}>
        {({ triggers: live, online }) => {
          const drafts = isMain
            ? []
            : Object.keys(written).filter((name) => !live.some((trigger) => trigger.name === name));
          if (!live.length && !drafts.length) {
            return (
              <EmptyState icon={CalendarClockIcon} title={t`No triggers yet`} action={create}>
                {isMain
                  ? t`Switch to a branch to add one, then publish it.`
                  : t`Build scores every Monday, or as soon as a new file arrives.`}
              </EmptyState>
            );
          }
          return (
            <>
              {!online && (
                <Alert>
                  <InfoIcon />
                  <AlertTitle>
                    <Trans>The scheduler cannot be reached</Trans>
                  </AlertTitle>
                  <AlertDescription>
                    <Trans>Next runs are not shown, and pausing does not work until it is back.</Trans>
                  </AlertDescription>
                </Alert>
              )}
              {live.length > 0 && live.every((trigger) => trigger.paused && !trigger.last_run) && (
                <Alert>
                  <InfoIcon />
                  <AlertTitle>
                    <Trans>No trigger is active yet</Trans>
                  </AlertTitle>
                  <AlertDescription>
                    <Trans>
                      The triggers of a new project are paused, so that nothing runs before you want it to. Switch on
                      the ones that you need.
                    </Trans>
                  </AlertDescription>
                </Alert>
              )}
              <Card data-guide="triggers" className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>
                        <Trans>Trigger</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Starts</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans context="what a trigger builds">Builds</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Next run</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Last run</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Active</Trans>
                      </TableHead>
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
                            ? t`Paused`
                            : trigger.next_run_at
                              ? trigger.watch
                                ? t`Looks ${moment(trigger.next_run_at)}`
                                : moment(trigger.next_run_at)
                              : online && (trigger.cron || trigger.watch)
                                ? t`Not scheduled. Pause and resume it`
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
                            <span className="text-muted-foreground">
                              <Trans>Never</Trans>
                            </span>
                          )}
                        </TableCell>
                        <TableCell>
                          <Hint text={allowed("trigger:write") ?? (trigger.paused ? t`Resume` : t`Pause`)}>
                            <span>
                              <Switch
                                checked={!trigger.paused}
                                disabled={Boolean(allowed("trigger:write")) || pause.isPending}
                                aria-label={t`${trigger.name} is active`}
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
                              <Button variant="ghost" size="icon-sm" aria-label={t`Actions`}>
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
                                <PlayIcon /> <Trans>Run now</Trans>
                              </DropdownMenuItem>
                              {trigger.webhook && (
                                <DropdownMenuItem onSelect={() => setAddressed(trigger.name)}>
                                  <WebhookIcon /> <Trans>Address</Trans>
                                </DropdownMenuItem>
                              )}
                              <DropdownMenuItem disabled={Boolean(locked)} onSelect={() => edit(trigger.name)}>
                                <PencilIcon /> {isMain ? t`Edit on a branch` : t`Edit`}
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                variant="destructive"
                                disabled={Boolean(locked) || !(trigger.name in written)}
                                onSelect={() => setDeleting(trigger.name)}
                              >
                                <Trash2Icon /> <Trans>Delete</Trans>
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
                          <StatusBadge tone="info">
                            <Trans>Starts after {branch} is published</Trans>
                          </StatusBadge>
                        </TableCell>
                        <TableCell className="text-right">
                          <Button variant="ghost" size="sm" onClick={() => edit(name)}>
                            <Trans>Edit</Trans>
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Card>
              {!isMain && (
                <p className="text-sm text-muted-foreground">
                  <Trans>
                    Changes to a trigger are saved on <Name>{branch}</Name> and take effect when you publish it. Pausing
                    takes effect at once.
                  </Trans>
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
        title={t`Delete the trigger ${deleting ?? ""}?`}
        description={t`It goes on running in prod until this branch is published.`}
        action={t`Delete on the branch`}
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
        <StatusBadge tone={error ? "destructive" : "warning"}>{error.slice(0, 80) || t`No address yet`}</StatusBadge>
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
              <Trans>looked</Trans> <Ago at={looked_at} />
            </>
          ) : (
            t`not looked yet`
          )}
        </>
      )}
      {address &&
        (address.used_at ? (
          <>
            <Trans>Last call</Trans> <Ago at={address.used_at} />
          </>
        ) : (
          t`Never called`
        ))}
    </div>
  );
}
