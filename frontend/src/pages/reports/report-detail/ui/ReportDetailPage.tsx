import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import {
  EllipsisIcon,
  FileCode2Icon,
  LockIcon,
  Maximize2Icon,
  Minimize2Icon,
  PencilIcon,
  PresentationIcon,
  PrinterIcon,
  RefreshCwIcon,
  SaveIcon,
  Trash2Icon,
} from "lucide-react";
import { useState } from "react";

import { branchKey, useEnvironment } from "@/entities/environment";
import { itemsSet, type Report, reportSet } from "@/entities/report";
import { useFileSave } from "@/features/file-save";
import {
  ActionButton,
  Ago,
  Confirm,
  EmptyState,
  ErrorState,
  Hint,
  IconButton,
  Loading,
  MarkdownLine,
  Page,
  PageHeader,
  Problem,
  StatusBadge,
  UnsavedGuard,
} from "@/shared/kit";
import { shortcutKeys } from "@/shared/lib/commands";
import { moment } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { Spinner } from "@/shared/ui/spinner";

import type { ReportSearch } from "../model/search";
import { useFull } from "../model/use-full";
import { usePaper } from "../model/use-paper";
import { useReport } from "../model/use-report";
import { ReportEditor } from "./ReportEditor";
import { ReportItemCard } from "./ReportItemCard";

const HOUR = 3_600_000;

export function ReportDetailPage() {
  const { report: name = "" } = useParams({ strict: false }) as { report?: string };
  const { env } = useEnvironment();
  return <Detail key={`${env}/${name}`} name={name} />;
}

function Detail({ name }: { name: string }) {
  const { project, env, branch, locked } = useEnvironment();
  const navigate = useNavigate();
  const search = useSearch({ strict: false }) as ReportSearch;
  const { list, found, file, report, hidden, numbers, answerOf } = useReport(name);
  const save = useFileSave();
  const [draft, setDraft] = useState<Report | null>(null);
  const [deleting, setDeleting] = useState(false);
  const { paper, print } = usePaper();
  const { full, open, leave } = useFull();
  const editing = Boolean(search.edit) && !locked && report !== null;
  const edit = (open: boolean) => {
    setDraft(null);
    void navigate({
      to: ".",
      search: ({ edit: _, ...rest }: ReportSearch) => (open ? { ...rest, edit: true } : rest),
      replace: true,
      ignoreBlocker: true,
    });
  };

  const error = list.error ?? file.error;
  // An error that comes later must not hide a draft, or whoever leaves the page loses it unasked.
  if (error && !draft) return <ErrorState error={error} className="m-6 border" />;
  if (list.data && !found)
    return (
      <Page>
        <EmptyState
          icon={PresentationIcon}
          title={`No report ${name} on ${branch}`}
          action={
            <Button variant="outline" asChild>
              <Link to="/projects/$project/reports" params={{ project }} search={{ env }}>
                All reports
              </Link>
            </Button>
          }
        />
      </Page>
    );
  if (!found || !file.data)
    return (
      <Page>
        <Loading />
      </Page>
    );

  const shown = (editing && draft) || report;
  const ages = (shown?.items ?? []).flatMap((item) => answerOf(item)?.built_at ?? []).toSorted();
  const [oldest, newest] = [ages[0], ages.at(-1)];
  const aged = Boolean(oldest && newest && Date.parse(newest) - Date.parse(oldest) > HOUR);
  const text = file.data;
  const store = () => {
    if (!draft) return edit(false);
    const { items, ...head } = draft;
    const content = itemsSet(reportSet(text.content, { ...head, title: head.title.trim() }), items);
    save.mutate(
      { message: `Edit the report ${head.title.trim()}`, files: [{ path: found.file, content, base_hash: text.hash }] },
      { onSuccess: () => edit(false) },
    );
  };
  return (
    <Page className={cn("print:max-w-none print:p-0", paper ? "max-w-3xl" : full && "max-w-none")}>
      <PageHeader
        title={shown?.title || found.title}
        badges={
          !editing &&
          !full && (
            <span className="flex flex-wrap gap-2 empty:hidden print:hidden">
              {report?.viewers && <StatusBadge tone="neutral">For viewers too</StatusBadge>}
              {Boolean(report?.send_to.length) && (
                <Hint text={`Goes to ${report?.send_to.join(", ")} when a build in prod has renewed its data`}>
                  <span tabIndex={0}>
                    <StatusBadge tone="neutral">Sent by e-mail</StatusBadge>
                  </span>
                </Hint>
              )}
            </span>
          )
        }
        description={shown?.description && <MarkdownLine text={shown.description} />}
        actions={
          <div className="flex flex-wrap items-center gap-2 print:hidden">
            {full ? (
              <IconButton label={`Leave full screen (${shortcutKeys("escape").join("")})`} onClick={leave}>
                <Minimize2Icon />
              </IconButton>
            ) : editing ? (
              <>
                <Button variant="outline" onClick={() => edit(false)}>
                  Cancel
                </Button>
                <Button disabled={save.isPending || (draft !== null && !draft.title.trim())} onClick={store}>
                  <SaveIcon /> Save
                </Button>
              </>
            ) : (
              <>
                <ActionButton variant="outline" blocked={locked} disabled={!report} onClick={() => edit(true)}>
                  <PencilIcon /> Edit
                </ActionButton>
                <Button variant="outline" title={`Shortcut: ${shortcutKeys("f").join("")}`} onClick={open}>
                  <Maximize2Icon /> Full screen
                </Button>
                <Button variant="outline" onClick={print}>
                  <PrinterIcon /> Print
                </Button>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="outline" size="icon" aria-label="More">
                      <EllipsisIcon />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem asChild>
                      <Link to="/projects/$project/files" params={{ project }} search={{ env, path: found.file }}>
                        <FileCode2Icon /> Open as text
                      </Link>
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem
                      variant="destructive"
                      disabled={Boolean(locked)}
                      onSelect={() => setDeleting(true)}
                    >
                      <Trash2Icon /> Delete the report
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </>
            )}
          </div>
        }
      />
      {oldest && (
        <p className="-mt-3 flex items-center gap-1.5 text-xs text-muted-foreground">
          <span>
            Data of {moment(oldest)}
            <span className="print:hidden">
              {" "}
              (<Ago at={oldest} />)
            </span>
            {aged && " or newer"}
          </span>
          <span className="print:hidden">
            {numbers.isFetching ? (
              <Spinner className="size-3.5" />
            ) : (
              <IconButton label="Read the numbers again" size="icon-xs" onClick={() => void numbers.refetch()}>
                <RefreshCwIcon />
              </IconButton>
            )}
          </span>
        </p>
      )}
      <Problem error={numbers.error} blocked={undefined} />
      {hidden && (
        <Alert className="print:hidden">
          <LockIcon />
          <AlertTitle>You see this report without its numbers</AlertTitle>
          <AlertDescription>
            They can show values of rows, which your role does not include. Whoever edits the report can open it for
            viewers.
          </AlertDescription>
        </Alert>
      )}
      {found.problem && (
        <p role="alert" className="text-sm text-destructive-ink">
          {found.file}: {found.problem}
        </p>
      )}
      <div className={cn(editing && "grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]")}>
        <div className="@container min-w-0">
          {shown?.items.length ? (
            <div data-guide="report" className="grid grid-cols-12 gap-4 print:gap-3">
              {shown.items.map((item, index) => (
                <ReportItemCard
                  // Items have no names, and two of them can be the same.
                  key={`${index} ${item.type}`}
                  item={item}
                  answer={answerOf(item)}
                  hidden={hidden !== undefined}
                  aged={aged}
                  pending={numbers.isPending && !numbers.error && !found.problem}
                />
              ))}
            </div>
          ) : (
            !found.problem && (
              <EmptyState icon={PresentationIcon} title="Nothing on this report yet">
                Draw a chart of a dataset or run a query, then click <strong>Add to report</strong> above it.
              </EmptyState>
            )
          )}
        </div>
        {editing && report && (
          <ReportEditor
            report={draft ?? report}
            columnsOf={(item) => answerOf(item)?.table?.columns}
            onChange={(change) => setDraft({ ...(draft ?? report), ...change })}
          />
        )}
      </div>
      <UnsavedGuard
        unsaved={editing && draft !== null}
        warning={(next, current) =>
          (next.pathname !== current.pathname || branchKey(next) !== branchKey(current) || !next.search.edit) &&
          "The edits of this report are not saved. Leaving it discards them."
        }
      />
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${found.title}?`}
        description="It is one commit on the branch, so the history keeps the report. Its datasets stay as they are."
        action="Delete"
        destructive
        onConfirm={() =>
          save.mutate(
            {
              message: `Delete the report ${found.title}`,
              files: [{ path: found.file, content: null, base_hash: text.hash }],
            },
            {
              onSuccess: () =>
                void navigate({ to: "/projects/$project/reports", params: { project }, search: { env } }),
            },
          )
        }
      />
    </Page>
  );
}
