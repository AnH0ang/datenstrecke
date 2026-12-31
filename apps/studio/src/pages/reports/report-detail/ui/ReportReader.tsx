import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link, useNavigate } from "@tanstack/react-router";
import { cn } from "cn";
import {
  CopyIcon,
  EllipsisIcon,
  FileCode2Icon,
  LockIcon,
  Maximize2Icon,
  Minimize2Icon,
  PencilIcon,
  PresentationIcon,
  PrinterIcon,
  RefreshCwIcon,
  Trash2Icon,
} from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { type ReportItem, reportFile, reportName, reportSet } from "@/entities/report";
import { useFileSave } from "@/features/file-save";
import {
  ActionButton,
  Ago,
  Confirm,
  EmptyState,
  Hint,
  IconButton,
  MarkdownLine,
  Page,
  PageHeader,
  Problem,
  StatusBadge,
} from "@/shared/kit";
import { shortcutKeys } from "@/shared/lib/commands";
import { moment } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import type { Choice } from "../model/search";
import { useFull } from "../model/use-full";
import { usePaper } from "../model/use-paper";
import type { useReport } from "../model/use-report";
import { ReaderFilters } from "./ReaderFilters";
import { ReportGrid } from "./ReportGrid";
import { ReportItemCard } from "./ReportItemCard";

const HOUR = 3_600_000;

type Props = {
  /** The report as the list of the branch has it. */
  found: { name: string; file: string; title: string; problem: string };
  file: { content: string; hash: string };
  read: ReturnType<typeof useReport>;
  choices: Choice[];
  onChoose: (choices: Choice[]) => void;
  onEdit: () => void;
};

/** A report as people read it. */
export function ReportReader({ found, file, read, choices, onChoose, onEdit }: Props) {
  const { project, env, locked } = useEnvironment();
  const navigate = useNavigate();
  const { list, report, hidden, numbers, answerOf } = read;
  const save = useFileSave();
  const [deleting, setDeleting] = useState(false);
  const { paper, print } = usePaper();
  const { full, open, leave } = useFull();

  const items = report?.items ?? [];
  const ages = items.flatMap((item) => answerOf(item)?.built_at ?? []).toSorted();
  const [oldest, newest] = [ages[0], ages.at(-1)];
  const aged = Boolean(oldest && newest && Date.parse(newest) - Date.parse(oldest) > HOUR);
  const rowsOf = (item: ReportItem) => answerOf(item)?.table?.rows.length;

  const copy = () => {
    const title = `Copy of ${found.title}`;
    const name = reportName(
      title,
      (list.data?.reports ?? []).map((other) => other.name),
    );
    // Whoever gets the report by e-mail did not ask for a second one.
    const content = reportSet(file.content, { title, send_to: [] });
    save.mutate(
      {
        message: `Copy the report ${found.title}`,
        files: [{ path: reportFile(name), content, base_hash: null }],
      },
      {
        onSuccess: () =>
          void navigate({
            to: "/projects/$project/reports/$report",
            params: { project, report: name },
            search: { env, edit: true },
          }),
      },
    );
  };

  return (
    <Page className={cn("print:max-w-none print:p-0", paper ? "max-w-3xl" : full && "max-w-none")}>
      <PageHeader
        title={found.title}
        badges={
          !full && (
            <span className="flex flex-wrap gap-2 empty:hidden print:hidden">
              {report?.viewers && (
                <StatusBadge tone="neutral">
                  <Trans>For viewers too</Trans>
                </StatusBadge>
              )}
              {Boolean(report?.send_to.length) && (
                <Hint text={t`Goes to ${(report?.send_to ?? []).join(", ")} when a build in prod has renewed its data`}>
                  <span tabIndex={0}>
                    <StatusBadge tone="neutral">
                      <Trans>Sent by e-mail</Trans>
                    </StatusBadge>
                  </span>
                </Hint>
              )}
            </span>
          )
        }
        description={report?.description && <MarkdownLine text={report.description} />}
        actions={
          <div className="flex flex-wrap items-center gap-2 print:hidden">
            {full ? (
              <IconButton label={t`Leave full screen (${shortcutKeys("escape").join("")})`} onClick={leave}>
                <Minimize2Icon />
              </IconButton>
            ) : (
              <>
                <ActionButton variant="outline" blocked={locked} disabled={!report} onClick={onEdit}>
                  <PencilIcon /> <Trans>Edit</Trans>
                </ActionButton>
                <Button variant="outline" title={`Shortcut: ${shortcutKeys("f").join("")}`} onClick={open}>
                  <Maximize2Icon /> <Trans>Full screen</Trans>
                </Button>
                <Button variant="outline" onClick={print}>
                  <PrinterIcon /> <Trans>Print</Trans>
                </Button>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="outline" size="icon" aria-label={t`More`}>
                      <EllipsisIcon />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem disabled={Boolean(locked) || !report || save.isPending} onSelect={copy}>
                      <CopyIcon /> <Trans>Duplicate the report</Trans>
                    </DropdownMenuItem>
                    <DropdownMenuItem asChild>
                      <Link to="/projects/$project/files" params={{ project }} search={{ env, path: found.file }}>
                        <FileCode2Icon /> <Trans>Open as text</Trans>
                      </Link>
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem
                      variant="destructive"
                      disabled={Boolean(locked)}
                      onSelect={() => setDeleting(true)}
                    >
                      <Trash2Icon /> <Trans>Delete the report</Trans>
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
            {aged ? t`Data of ${moment(oldest)} or newer` : t`Data of ${moment(oldest)}`}
            <span className="print:hidden">
              {" "}
              (<Ago at={oldest} />)
            </span>
          </span>
          <span className="print:hidden">
            {numbers.isFetching ? (
              <Spinner className="size-3.5" />
            ) : (
              <IconButton label={t`Read the numbers again`} size="icon-xs" onClick={() => void numbers.refetch()}>
                <RefreshCwIcon />
              </IconButton>
            )}
          </span>
        </p>
      )}
      <ReaderFilters filters={numbers.data?.filters ?? []} choices={choices} onChange={onChoose} />
      <Problem error={numbers.error} blocked={undefined} />
      {hidden && (
        <Alert className="print:hidden">
          <LockIcon />
          <AlertTitle>
            <Trans>You see this report without its numbers</Trans>
          </AlertTitle>
          <AlertDescription>
            <Trans>
              They can show values of rows, which your role does not include. Whoever edits the report can open it for
              viewers.
            </Trans>
          </AlertDescription>
        </Alert>
      )}
      {found.problem && (
        <p role="alert" className="text-sm text-destructive-ink">
          {found.file}: {found.problem}
        </p>
      )}
      {items.length ? (
        <div className={cn(numbers.isPlaceholderData && "opacity-60 transition-opacity")}>
          <ReportGrid items={items} rowsOf={rowsOf}>
            {(item) => (
              <ReportItemCard
                item={item}
                answer={answerOf(item)}
                hidden={hidden !== undefined}
                aged={aged}
                // Right after a save, the numbers are the ones from before.
                pending={(numbers.isPending || numbers.isPlaceholderData) && !numbers.error && !found.problem}
              />
            )}
          </ReportGrid>
        </div>
      ) : (
        !found.problem && (
          <EmptyState
            icon={PresentationIcon}
            title={t`Nothing on this report yet`}
            action={
              <ActionButton variant="outline" blocked={locked} onClick={onEdit}>
                <PencilIcon /> <Trans>Edit</Trans>
              </ActionButton>
            }
          >
            <Trans>Charts, key figures, tables and texts are added while you edit it.</Trans>
          </EmptyState>
        )
      )}
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t`Delete ${found.title}?`}
        description={t`It is one commit on the branch, so the history keeps the report. Its datasets stay as they are.`}
        action={t`Delete`}
        destructive
        onConfirm={() =>
          save.mutate(
            {
              message: `Delete the report ${found.title}`,
              files: [{ path: found.file, content: null, base_hash: file.hash }],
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
