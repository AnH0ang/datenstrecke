import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import {
  CalendarClockIcon,
  CircleStopIcon,
  ExternalLinkIcon,
  MoreHorizontalIcon,
  PlayIcon,
  UserIcon,
  XIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { isActive, RunBadge, runTargets } from "@/entities/run";
import { BuildButton, BuildDialog, type BuildRequest, requestAgain } from "@/features/build-start";
import {
  cursorPages,
  errorText,
  nodeListOptions,
  runCancelMutation,
  type RunListOutput,
  runListInfiniteOptions,
} from "@/shared/api";
import { word } from "@/shared/i18n";
import { Ago, Combobox, EmptyState, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import { duration, moment, shortHash } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import type { RunSearch } from "../model/search";

const STATUSES = { running: "queued,running", succeeded: "succeeded", failed: "failed", cancelled: "cancelled" };
const STATUS_TITLES = { running: t`Running`, succeeded: t`Succeeded`, failed: t`Failed`, cancelled: t`Cancelled` };

export function RunListPage() {
  const { path, query, project, env, allowed } = useEnvironment();
  const search = useSearch({ from: "/_app/projects/$project/runs/" });
  const navigate = useNavigate({ from: "/projects/$project/runs/" });
  const client = useQueryClient();
  const [again, setAgain] = useState<BuildRequest | null>(null);
  const set = (changes: Record<string, string | undefined>) =>
    void navigate({
      search: (before) =>
        Object.fromEntries(Object.entries({ ...before, ...changes }).filter(([, value]) => value)) as RunSearch,
      replace: true,
    });
  const status = search.status ? STATUSES[search.status as keyof typeof STATUSES] : undefined;
  const filters = {
    ...(status ? { status } : {}),
    ...(search.starter ? { starter: search.starter } : {}),
    ...(search.node ? { node: search.node } : {}),
  };
  const options = runListInfiniteOptions({ path, query: { ...query, ...filters } });
  const runs = useInfiniteQuery({
    ...options,
    ...cursorPages,
    select: ({ pages }) => pages.flatMap((page) => page.results),
    refetchInterval: ({ state }) => (state.data?.pages[0]?.results.some((run) => isActive(run.status)) ? 2000 : 15_000),
  });
  const { data: nodes } = useQuery({ ...nodeListOptions({ path, query }), enabled: !allowed("dataset:read") });
  const cancel = useMutation({
    ...runCancelMutation(),
    onSuccess: () => {
      toast.success(t`The run is being cancelled`);
      void client.invalidateQueries({ queryKey: options.queryKey });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const filtered = Object.keys(filters).length > 0;
  return (
    <Page>
      <PageHeader
        title={t`Runs`}
        description={
          <Trans>
            Every build in <Name>{env}</Name>, newest first.
          </Trans>
        }
        actions={<BuildButton label={t`Plan and build`} />}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={search.status ?? "all"}
          onValueChange={(value) => set({ status: value === "all" ? undefined : value })}
        >
          <SelectTrigger className="w-40" aria-label={t`Status`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">
              <Trans>Any status</Trans>
            </SelectItem>
            {Object.entries(STATUS_TITLES).map(([name, title]) => (
              <SelectItem key={name} value={name}>
                {title}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={search.starter ?? "all"}
          onValueChange={(value) => set({ starter: value === "all" ? undefined : value })}
        >
          <SelectTrigger className="w-44" aria-label={t`Started by`}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">
              <Trans>Started by anyone</Trans>
            </SelectItem>
            <SelectItem value="person">
              <Trans>Started by a person</Trans>
            </SelectItem>
            <SelectItem value="trigger">
              <Trans>Started by a trigger</Trans>
            </SelectItem>
          </SelectContent>
        </Select>
        {/* A run matches a transform that it ran, and a dataset that one of its steps wrote or read. */}
        <Combobox
          className="w-64"
          value={search.node ?? ""}
          onChange={(node) => set({ node })}
          options={(nodes?.nodes ?? []).map((node) => ({
            value: node.node,
            hint: node.role === "dataset" ? word(node.kind) : t`${node.type} transform`,
          }))}
          placeholder={t`Any transform or dataset`}
        />
        {filtered && (
          <Button variant="ghost" onClick={() => set({ status: undefined, starter: undefined, node: undefined })}>
            <XIcon /> <Trans>Clear</Trans>
          </Button>
        )}
        <ToggleGroup
          type="single"
          variant="outline"
          className="ml-auto"
          value={search.view ?? "list"}
          onValueChange={(value) => value && set({ view: value === "timeline" ? value : undefined })}
        >
          <ToggleGroupItem value="list">
            <Trans>List</Trans>
          </ToggleGroupItem>
          <ToggleGroupItem value="timeline">
            <Trans>Timeline</Trans>
          </ToggleGroupItem>
        </ToggleGroup>
      </div>
      <Loaded query={runs}>
        {(all) => {
          if (!all.length) {
            return (
              <EmptyState
                icon={PlayIcon}
                title={filtered ? t`No run matches these filters` : t`No runs in ${env} yet`}
                action={!filtered && <BuildButton label={t`Plan and build`} />}
              >
                {!filtered &&
                  t`A build brings datasets up to date. Its plan shows which steps run, and why, before anything starts.`}
              </EmptyState>
            );
          }
          return search.view === "timeline" ? (
            <Timeline runs={all} project={project} env={env} />
          ) : (
            <Card data-guide="runs" className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      <Trans>Run</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Status</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Started by</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Commit</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Started</Trans>
                    </TableHead>
                    <TableHead className="text-right">
                      <Trans>Duration</Trans>
                    </TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((run) => (
                    <TableRow key={run.id} className="relative h-14">
                      <TableCell className="max-w-72">
                        <Link
                          to="/projects/$project/runs/$run"
                          params={{ project, run: run.id }}
                          search={{ env }}
                          className="font-mono text-[0.8125rem] font-bold after:absolute after:inset-0 hover:underline"
                        >
                          {run.id.slice(-6)}
                        </Link>
                        <div
                          className={cn(
                            "truncate text-xs text-muted-foreground",
                            run.targets.length > 0 && "font-mono",
                          )}
                        >
                          {runTargets(run)}
                        </div>
                      </TableCell>
                      <TableCell>
                        <RunBadge status={run.status} />
                        {isActive(run.status) && run.node_count > 0 && (
                          <span className="ml-2 text-xs text-muted-foreground tabular-nums">
                            <Trans>
                              {run.node_done} of {run.node_count} steps
                            </Trans>
                          </span>
                        )}
                      </TableCell>
                      <TableCell>
                        <span className="flex items-center gap-1.5">
                          {run.trigger ? (
                            <CalendarClockIcon className="size-3.5 text-muted-foreground" />
                          ) : (
                            <UserIcon className="size-3.5 text-muted-foreground" />
                          )}
                          <span className="truncate">{run.trigger || run.starter}</span>
                        </span>
                      </TableCell>
                      <TableCell className="font-mono text-[0.8125rem] text-muted-foreground">
                        {shortHash(run.commit)}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        <Ago at={run.created_at} className="relative" />
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {isActive(run.status) ? "–" : duration(run.duration)}
                      </TableCell>
                      <TableCell>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon-sm" className="relative z-10" aria-label={t`Actions`}>
                              <MoreHorizontalIcon />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem asChild>
                              <Link
                                to="/projects/$project/runs/$run"
                                params={{ project, run: run.id }}
                                search={{ env }}
                              >
                                <ExternalLinkIcon /> <Trans>Open</Trans>
                              </Link>
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              disabled={Boolean(allowed("run:read"))}
                              onSelect={() => setAgain(requestAgain(run))}
                            >
                              <PlayIcon /> <Trans>Build again</Trans>
                            </DropdownMenuItem>
                            {isActive(run.status) && (
                              <DropdownMenuItem
                                variant="destructive"
                                disabled={Boolean(allowed("run:cancel"))}
                                onSelect={() => cancel.mutate({ path: { project, run: run.id }, query })}
                              >
                                <CircleStopIcon /> <Trans>Cancel</Trans>
                              </DropdownMenuItem>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          );
        }}
      </Loaded>
      {runs.hasNextPage && (
        <Button
          variant="outline"
          className="self-center"
          onClick={() => void runs.fetchNextPage()}
          disabled={runs.isFetchingNextPage}
        >
          <Trans>Show older runs</Trans>
        </Button>
      )}
      <BuildDialog request={again} onClose={() => setAgain(null)} />
    </Page>
  );
}

const BARS: Record<string, string> = {
  succeeded: "bg-success",
  failed: "bg-destructive",
  running: "bg-info",
  queued: "bg-info/50",
  cancelled: "bg-secondary-background",
};

/** When runs happened and how long they took. One lane per starter. */
function Timeline({ runs, project, env }: { runs: RunListOutput[]; project: string; env: string }) {
  const start = Math.min(...runs.map((run) => Date.parse(run.created_at)));
  const end = Math.max(Date.now(), ...runs.map((run) => Date.parse(run.finished_at ?? run.created_at)));
  const span = Math.max(end - start, 60_000);
  const lanes = [...Map.groupBy(runs, (run) => run.trigger || t`People`)];
  const place = (time: number) => `${((time - start) / span) * 100}%`;
  return (
    <Card className="gap-0 p-5">
      {lanes.map(([lane, items]) => (
        <div key={lane} className="flex items-center gap-4 border-b border-border/20 py-3 last:border-b-0">
          <span className="w-36 shrink-0 truncate text-sm">{lane}</span>
          <div className="relative h-6 min-w-0 flex-1 rounded-sm bg-muted">
            {items.map((run) => {
              const from = Date.parse(run.started_at ?? run.created_at);
              const to = Date.parse(run.finished_at ?? new Date().toISOString());
              return (
                <Link
                  key={run.id}
                  to="/projects/$project/runs/$run"
                  params={{ project, run: run.id }}
                  search={{ env }}
                  title={`${runTargets(run)}, ${word(run.status)}, ${moment(run.created_at)}, ${duration(run.duration)}`}
                  aria-label={t`Run ${run.id.slice(-6)}, ${word(run.status)}`}
                  className={`absolute top-1 h-4 min-w-2.5 rounded-xs border hover:bg-main ${BARS[run.status] ?? ""}`}
                  style={{ left: place(from), width: `${Math.max(((to - from) / span) * 100, 0.4)}%` }}
                />
              );
            })}
          </div>
        </div>
      ))}
      <div className="flex justify-between pt-3 pl-40 text-xs text-muted-foreground">
        <span>{moment(new Date(start).toISOString())}</span>
        <span>{moment(new Date(end).toISOString())}</span>
      </div>
    </Card>
  );
}
