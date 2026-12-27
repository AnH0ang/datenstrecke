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
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { RunBadge } from "@/entities/run";
import { useAllowed } from "@/entities/session";
import { useManifest } from "@/features/file-save";
import { errorText, graphGetOptions, triggerListOptions, triggerPauseMutation, triggerRunMutation } from "@/shared/api";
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

import { type Draft, inWords, TriggerSheet } from "./TriggerSheet";

const FRESH: Draft = {
  name: "",
  cron: "0 5 * * *",
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  build: [],
  params: {},
};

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
  const failed = (error: unknown) => toast.error(errorText(error));
  const pause = useMutation({
    ...triggerPauseMutation(),
    onSuccess: () => void client.invalidateQueries({ queryKey: options.queryKey }),
    onError: failed,
  });
  const run = useMutation({
    ...triggerRunMutation(),
    onSuccess: ({ id }) =>
      void navigate({ to: "/projects/$project/runs/$run", params: { project, run: id }, search: { env: "prod" } }),
    onError: failed,
  });
  // What is written on the branch, next to what runs from main.
  const written = (manifest.value.triggers ?? {}) as Record<string, Omit<Draft, "name">>;
  const edit = (name: string) => setDraft({ ...FRESH, ...written[name], params: written[name]?.params ?? {}, name });
  const create = (
    <ActionButton blocked={locked} onClick={() => setDraft(FRESH)}>
      <PlusIcon /> New trigger
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Triggers"
        description="Schedules that build datasets in prod. A build with nothing stale does nothing and records no run."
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
                  : "Build scores every Monday, or retrain a model once a month."}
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
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Trigger</TableHead>
                      <TableHead>Schedule</TableHead>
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
                        <TableCell className="font-mono text-[13px] font-bold">{trigger.name}</TableCell>
                        <TableCell className="whitespace-normal">
                          {inWords(trigger.cron) ?? trigger.cron}
                          <div className="text-xs text-muted-foreground">
                            <span className="font-mono">{trigger.cron}</span> · {trigger.timezone}
                          </div>
                        </TableCell>
                        <TableCell className="max-w-48 truncate font-mono text-[13px]">
                          {trigger.build.join(", ")}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {trigger.paused ? "Paused" : trigger.next_run_at ? moment(trigger.next_run_at) : "–"}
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
                        <TableCell className="font-mono text-[13px] font-bold">{name}</TableCell>
                        <TableCell className="whitespace-normal">
                          {inWords(written[name]?.cron ?? "") ?? written[name]?.cron}
                        </TableCell>
                        <TableCell className="font-mono text-[13px]">{written[name]?.build.join(", ")}</TableCell>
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
                  Changes to a schedule are saved on <Name>{branch}</Name> and take effect when you publish it. Pausing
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
          .map((node) => ({ name: node.node, kind: node.kind }))}
        onClose={() => setDraft(null)}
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
