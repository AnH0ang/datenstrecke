import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import {
  ChevronRightIcon,
  FileIcon,
  FlaskConicalIcon,
  FolderIcon,
  LockIcon,
  PlusIcon,
  SaveIcon,
  SparklesIcon,
  Trash2Icon,
} from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { branchKey, useEnvironment } from "@/entities/environment";
import { AGENTS, EMPTY_FLOW, isFlow, MANIFEST, useCheck } from "@/entities/flow";
import { useFileSave } from "@/features/file-save";
import { errorText, fileGetOptions, fileListOptions, testRunMutation } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton, Confirm, EmptyState, ErrorState, IconButton, StatusBadge, UnsavedGuard } from "@/shared/kit";
import { useCommands } from "@/shared/lib/commands";
import { bytes } from "@/shared/lib/format";
import { NARROW, useMedia } from "@/shared/lib/hooks";
import { Button } from "@datenstrecke/ui/components/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Input } from "@datenstrecke/ui/components/input";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@datenstrecke/ui/components/resizable";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { HeaderActions } from "@/widgets/app-shell";
import { CodeEditor } from "@/widgets/code-editor";

type Tree = { folders: Map<string, Tree>; files: string[] };

function treeOf(paths: string[]): Tree {
  const root: Tree = { folders: new Map(), files: [] };
  for (const path of paths) {
    const parts = path.split("/");
    let at = root;
    for (const part of parts.slice(0, -1)) {
      if (!at.folders.has(part)) at.folders.set(part, { folders: new Map(), files: [] });
      at = at.folders.get(part) as Tree;
    }
    at.files.push(path);
  }
  return root;
}

const isYaml = (path: string) => path === MANIFEST || /^(flows|tests|reports)\//.test(path);
const STARTS: Record<string, string> = {
  py: 'import polars as pl\n\n\ndef my_step(rows: pl.LazyFrame, *, minimum: int = 0) -> pl.LazyFrame:\n    """Say what the step does."""\n    return rows\n',
  yaml: EMPTY_FLOW,
};
const EMPTY_REPORT = "title: New report\nitems: []\n";
/** Headings that help to write one. A model reads all of it, so nothing here can be mistaken for a rule. */
const EMPTY_AGENTS = "# Rules for this project\n\n## Names\n\n## How we build\n\n## Ask a person first\n";

function Folder({
  tree,
  open,
  onOpen,
  changed,
  depth = 0,
}: {
  tree: Tree;
  open: string;
  onOpen: (path: string) => void;
  changed: Set<string>;
  depth?: number;
}) {
  return (
    <>
      {[...tree.folders].map(([name, inner]) => (
        <Collapsible key={name} defaultOpen={name !== "fixtures"}>
          <CollapsibleTrigger
            className="flex h-7 w-full items-center gap-1.5 rounded-md border border-transparent px-2 text-sm hover:bg-accent [&[data-state=open]>svg:first-child]:rotate-90"
            style={{ paddingLeft: 8 + depth * 14 }}
          >
            <ChevronRightIcon className="size-3.5 text-muted-foreground transition-transform" />
            <FolderIcon className="size-4 text-muted-foreground" /> {name}
          </CollapsibleTrigger>
          <CollapsibleContent>
            <Folder tree={inner} open={open} onOpen={onOpen} changed={changed} depth={depth + 1} />
          </CollapsibleContent>
        </Collapsible>
      ))}
      {tree.files.map((path) => (
        <button
          key={path}
          type="button"
          aria-current={path === open}
          onClick={() => onOpen(path)}
          className="flex h-7 w-full items-center gap-1.5 rounded-md border border-transparent px-2 text-left text-sm hover:bg-accent aria-current:border-border aria-current:font-bold aria-current:on-main"
          style={{ paddingLeft: 28 + depth * 14 }}
        >
          <FileIcon className="size-4 shrink-0 text-muted-foreground" />
          <span className="truncate">{path.split("/").at(-1)}</span>
          {changed.has(path) && (
            <span className="ml-auto size-2.5 shrink-0 rounded-full border-[1.5px] bg-warning" title={t`Unsaved`} />
          )}
        </button>
      ))}
    </>
  );
}

/** The project's files as text. Every save is one commit on the branch. */
export function FilesPage() {
  const { path, query, branch, project, env, isMain, allowed } = useEnvironment();
  const narrow = useMedia(NARROW);
  const search = useSearch({ from: "/_app/projects/$project/files" });
  const navigate = useNavigate({ from: "/projects/$project/files" });
  const list = useQuery(fileListOptions({ path, query: { ref: branch } }));
  const open = search.path ?? MANIFEST;
  const go = (next: string) => void navigate({ search: { env, path: next } });
  const entry = list.data?.files.find((file) => file.path === open);
  const file = useQuery({
    ...fileGetOptions({ path: { ...path, path: open }, query: { ref: branch } }),
    enabled: entry !== undefined,
  });
  const check = useCheck();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const save = useFileSave();
  const create = (target: string, content: string, onSuccess: () => void) =>
    save.mutate({ message: `Add ${target}`, files: [{ path: target, content, base_hash: null }] }, { onSuccess });
  const creation = useAppForm({
    defaultValues: { path: "" },
    onSubmit: ({ value, formApi }) => {
      const target = value.path.trim();
      const start = target.startsWith("reports/")
        ? EMPTY_REPORT
        : target === AGENTS
          ? EMPTY_AGENTS
          : isFlow(target)
            ? STARTS.yaml
            : (STARTS[target.split(".").at(-1) ?? ""] ?? "\n");
      create(target, target.startsWith("tests/") && target.endsWith(".yaml") ? "{}\n" : (start ?? "\n"), () => {
        setCreating(false);
        formApi.reset();
        go(target);
      });
    },
  });
  const tests = useMutation({
    ...testRunMutation(),
    onSuccess: ({ tests: results }) => {
      const failed = results.filter((item) => !item.passed);
      if (!results.length) toast.info(t`There are no flow tests in the tests folder`);
      else if (failed.length)
        toast.error(t`${failed.length} of ${results.length} flow tests failed`, {
          // A flow test runs one transform on fixture rows.
          description: failed
            .map(
              (item) =>
                `${item.transform ? t`${item.name}, on ${item.transform}` : item.name}: ${item.message.split("\n")[0]}`,
            )
            .join("\n"),
        });
      else toast.success(t`All ${results.length} flow tests passed`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  useEffect(() => setDrafts({}), [project, branch]);

  const text = drafts[open] ?? file.data?.content;
  const dirty = drafts[open] !== undefined && drafts[open] !== file.data?.content;
  const changed = useMemo(() => new Set(Object.keys(drafts)), [drafts]);
  const lock = isMain ? t`main is read-only. Edit on a branch` : allowed(isYaml(open) ? "flow:write" : "code:write");
  const commit = () => {
    if (!dirty || lock) return;
    save.mutate(
      {
        message: `Edit ${open}`,
        files: [{ path: open, content: drafts[open] ?? "", base_hash: file.data?.hash ?? null }],
      },
      { onSuccess: () => setDrafts(({ [open]: _, ...rest }) => rest) },
    );
  };
  useCommands([
    {
      id: "file:save",
      title: t`Save ${open}`,
      group: "Page",
      shortcut: "mod+s",
      run: commit,
      disabled: lock ?? (dirty ? undefined : t`Nothing to save`),
    },
    {
      id: "file:new",
      title: t`New file`,
      group: "Page",
      run: () => setCreating(true),
      disabled: isMain ? t`main is read-only` : undefined,
    },
    {
      id: "file:tests",
      title: t`Run the flow tests`,
      group: "Page",
      run: () => tests.mutate({ path, query }),
      disabled: allowed("flow:run"),
    },
  ]);
  // An error that comes later must not hide the drafts, or whoever leaves the page loses them unasked.
  if (list.error && !changed.size)
    return <ErrorState error={list.error} retry={() => void list.refetch()} className="m-6 border" />;
  const markers = (check.data?.diagnostics ?? [])
    .filter((item) => item.file === open && !dirty)
    .map((item) => ({ line: item.line, message: item.message, severity: item.severity }));
  return (
    <>
      <HeaderActions>
        <ActionButton
          variant="outline"
          size="sm"
          blocked={allowed("flow:run")}
          disabled={tests.isPending}
          onClick={() => tests.mutate({ path, query })}
        >
          <FlaskConicalIcon /> {tests.isPending ? t`Testing…` : t`Run flow tests`}
        </ActionButton>
        <ActionButton size="sm" blocked={lock} disabled={!dirty || save.isPending} onClick={commit}>
          <SaveIcon /> <Trans>Save</Trans>
        </ActionButton>
      </HeaderActions>
      <ResizablePanelGroup
        key={narrow ? "narrow" : "wide"}
        orientation={narrow ? "vertical" : "horizontal"}
        className="h-full"
      >
        <ResizablePanel
          id="tree"
          defaultSize={narrow ? "35" : 260}
          minSize={narrow ? 96 : 180}
          maxSize={narrow ? "60%" : "40%"}
          groupResizeBehavior="preserve-pixel-size"
        >
          <div className="flex h-full flex-col">
            <div className="flex h-12 shrink-0 items-center justify-between border-b bg-card pr-2 pl-4 text-xs text-muted-foreground">
              {plural(list.data?.files.length ?? 0, { one: "# file", other: "# files" })}
              <IconButton
                label={t`New file`}
                blocked={isMain ? t`main is read-only. Edit on a branch` : undefined}
                onClick={() => setCreating(true)}
              >
                <PlusIcon />
              </IconButton>
            </div>
            <nav className="min-h-0 flex-1 overflow-auto p-2" aria-label={t`Files`}>
              {list.data ? (
                <Folder
                  tree={treeOf(list.data.files.map((item) => item.path))}
                  open={open}
                  onOpen={go}
                  changed={changed}
                />
              ) : (
                <Skeleton className="h-48" />
              )}
            </nav>
          </div>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel id="text" minSize={narrow ? 160 : 320}>
          <div className="flex h-full min-h-0 flex-col">
            <div className="flex h-12 shrink-0 items-center gap-2 border-b bg-card px-4 text-sm">
              <span className="truncate font-mono text-[0.8125rem]">{open}</span>
              {entry && <span className="text-xs text-muted-foreground">{bytes(entry.size)}</span>}
              {lock && (
                <StatusBadge tone="neutral">
                  <LockIcon className="size-3" /> {lock}
                </StatusBadge>
              )}
              {!lock && entry && open !== MANIFEST && (
                <div className="ml-auto flex">
                  <IconButton label={t`Delete the file`} onClick={() => setDeleting(true)}>
                    <Trash2Icon />
                  </IconButton>
                </div>
              )}
            </div>
            {list.data && !entry && open === AGENTS ? (
              <EmptyState
                icon={SparklesIcon}
                title={t`No rules for the assistant yet`}
                className="border-0"
                action={
                  <ActionButton
                    blocked={lock}
                    disabled={save.isPending}
                    onClick={() => create(AGENTS, EMPTY_AGENTS, () => undefined)}
                  >
                    <PlusIcon /> <Trans>Create {AGENTS}</Trans>
                  </ActionButton>
                }
              >
                <Trans>
                  Say how things are named and built in this project. The assistant and other agents read it on every
                  branch that has the file.
                </Trans>
              </EmptyState>
            ) : list.data && !entry ? (
              <EmptyState icon={FileIcon} title={t`No file ${open} on ${branch}`} className="border-0" />
            ) : file.error ? (
              <ErrorState error={file.error} className="border-0" />
            ) : text === undefined ? (
              <Skeleton className="m-4 flex-1" />
            ) : (
              <Suspense fallback={<Skeleton className="m-4 flex-1" />}>
                <CodeEditor
                  key={`${branch}/${open}`}
                  path={open}
                  value={text}
                  readOnly={Boolean(lock)}
                  markers={markers}
                  line={search.line}
                  className="flex-1"
                  onChange={(next) =>
                    setDrafts((before) =>
                      next === file.data?.content
                        ? Object.fromEntries(Object.entries(before).filter(([key]) => key !== open))
                        : { ...before, [open]: next },
                    )
                  }
                />
              </Suspense>
            )}
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <Form form={creation} className="grid gap-6">
            <DialogHeader>
              <DialogTitle>
                <Trans>New file</Trans>
              </DialogTitle>
              <DialogDescription>
                <Trans>
                  Flows live in flows/, Python steps in steps/, tests in tests/, reports in reports/. {AGENTS} holds the
                  rules for the assistant.
                </Trans>
              </DialogDescription>
            </DialogHeader>
            <creation.Field name="path">
              {(field) => (
                <Input
                  autoFocus
                  value={field.state.value}
                  onChange={(event) => field.handleChange(event.target.value)}
                  onBlur={field.handleBlur}
                  placeholder="steps/cleaning.py"
                  aria-label={t`Path`}
                  className="font-mono"
                />
              )}
            </creation.Field>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreating(false)}>
                <Trans>Cancel</Trans>
              </Button>
              <creation.Subscribe selector={(state) => !state.values.path.trim()}>
                {(empty) => (
                  <Button type="submit" disabled={empty || save.isPending}>
                    <Trans>Create</Trans>
                  </Button>
                )}
              </creation.Subscribe>
            </DialogFooter>
          </Form>
        </DialogContent>
      </Dialog>
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t`Delete ${open}?`}
        description={t`It is one commit on the branch, so the history keeps the file.`}
        action={t`Delete`}
        destructive
        onConfirm={() =>
          save.mutate(
            { message: `Delete ${open}`, files: [{ path: open, content: null, base_hash: entry?.hash ?? null }] },
            {
              onSuccess: () => {
                setDrafts(({ [open]: _, ...rest }) => rest);
                go(MANIFEST);
              },
            },
          )
        }
      />
      <UnsavedGuard
        unsaved={changed.size > 0}
        warning={(next, current) =>
          (next.pathname !== current.pathname || branchKey(next) !== branchKey(current)) &&
          t`These edits are not saved: ${[...changed].join(", ")}. Leaving this page discards them.`
        }
      />
      <span className={cn("sr-only")} aria-live="polite">
        {dirty ? t`Unsaved changes` : ""}
      </span>
    </>
  );
}
