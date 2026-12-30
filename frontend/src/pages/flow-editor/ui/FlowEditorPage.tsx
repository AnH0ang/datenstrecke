import { plural, t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import {
  BoxSelectIcon,
  CopyIcon,
  DatabaseIcon,
  ExternalLinkIcon,
  EyeIcon,
  EyeOffIcon,
  FileTextIcon,
  FolderInputIcon,
  FoldHorizontalIcon,
  GitMergeIcon,
  KeyboardIcon,
  LockIcon,
  type LucideIcon,
  MoreHorizontalIcon,
  PanelBottomCloseIcon,
  PanelRightCloseIcon,
  PencilIcon,
  PlayIcon,
  PlusIcon,
  PowerIcon,
  PowerOffIcon,
  SaveIcon,
  SparklesIcon,
  SquarePenIcon,
  StepForwardIcon,
  StickyNoteIcon,
  Table2Icon,
  Trash2Icon,
  TriangleAlertIcon,
  UploadIcon,
  WorkflowIcon,
  XIcon,
} from "lucide-react";
import { type DragEvent, Fragment, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import * as flows from "@/entities/flow";
import { RunBadge } from "@/entities/run";
import { BranchCreate } from "@/features/branch-switch";
import { BuildDialog, type BuildRequest } from "@/features/build-start";
import { useHandover } from "@/features/run-explain";
import { errorCode, errorText, uploadCreateMutation, uploadListQueryKey } from "@/shared/api";
import { NameDialog } from "@/shared/form";
import { ActionButton, Combobox, Confirm, EmptyState, ErrorState, IconButton, Page, StatusBadge } from "@/shared/kit";
import { type Command, useCommands } from "@/shared/lib/commands";
import { ago } from "@/shared/lib/format";
import { useMedia } from "@/shared/lib/media";
import { useStored } from "@/shared/lib/storage";
import { Button } from "@/shared/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/shared/ui/resizable";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Skeleton } from "@/shared/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";
import { HeaderActions } from "@/widgets/app-shell";
import { AssistantActions, AssistantPane, useAssistant } from "@/widgets/assistant";
import { CodeEditor } from "@/widgets/code-editor";
import { PreviewPane } from "@/widgets/data-table";
import { FlowCanvas, type FlowCanvasHandle, type Side } from "@/widgets/flow-canvas";

import type { Addition } from "../model/additions";
import { cardsBuild, type Color, COLORS, framesIn, groupsOf, membersOf, statusOf } from "../model/cards";
import { useBranchChanges, useLiveRun, useNodeStates, useOpenDocument } from "../model/data";
import { type Export, EXPORTS, exportSave } from "../model/export";
import { type Filter, filtersRead, type Wanted } from "../model/find";
import { type Fold, foldOf, foldsRead, foldsReveal } from "../model/folds";
import { useRenames } from "../model/renames";
import { useFlowSearch } from "../model/search";
import { useFind } from "../model/use-find";
import { AddPicker } from "./AddPicker";
import { documentOf } from "./FlowDocument";
import { FindBar } from "./FindBar";
import { Inspector } from "./Inspector";
import { NewerVersion } from "./NewerVersion";
import { ReplaceDialog, type Replacing } from "./ReplaceDialog";
import { SaveDialog } from "./SaveDialog";
import { TableDialog, type Typing, typingNew } from "./TableDialog";
import { Toolbar } from "./Toolbar";
import { textOf } from "@/shared/lib/text";

type Point = { x: number; y: number };
type Wire = { source: string; target: string; port: string };
/** What is about to be added: a transform after a dataset, or before the input that a wire leads to. */
type Pending = { from?: string; edge?: Wire; at?: Point };
/** A menu at a point of the screen: of the selection, of a group, or of a place on the empty canvas. */
type Menu = { at: Point; group?: string; place?: Point; near?: string | undefined };
type Naming =
  | { kind: "rename"; node: string }
  | { kind: "group"; nodes: string[] }
  | { kind: "regroup"; group: string }
  | { kind: "move"; nodes: string[] }
  | { kind: "flow" };

/** What brings back or takes away the nodes on one side of the selection. */
const foldTitle = (side: "before" | "after", hidden: boolean) =>
  side === "before"
    ? hidden
      ? t`Show what is before the selection`
      : t`Hide what is before the selection`
    : hidden
      ? t`Show what is after the selection`
      : t`Hide what is after the selection`;

const DATA_FILE = /\.(parquet|csv|tsv|ndjson|jsonl|json|xlsx|arrow|ipc|feather|avro)$/i;

export function FlowEditorPage() {
  const document = useOpenDocument();
  if (document.error) {
    return (
      <Page>
        <ErrorState error={document.error} retry={document.retry} />
      </Page>
    );
  }
  if (!document.ready) return <Skeleton className="m-4 h-[calc(100%-2rem)]" aria-label={t`Loading the flow`} />;
  return (
    <div className="flex h-full flex-col">
      {document.newest && <NewerVersion key={document.newest.commit} newest={document.newest} />}
      <div className="min-h-0 flex-1">
        <Editor />
      </div>
    </div>
  );
}

function Editor() {
  const { project, env, branch, isMain, allowed, locked, path } = useEnvironment();
  const { search, set } = useFlowSearch();
  const { base, files, past, future, edit, undo, redo } = flows.useFlowDocument();
  const navigate = useNavigate();
  const client = useQueryClient();
  const narrow = useMedia("(max-width: 1023px)");
  const canvas = useRef<FlowCanvasHandle>(null);
  /** The field of the search is in the toolbar on a wide canvas, and in the bar above it on a narrow one. */
  const wideField = useRef<HTMLInputElement>(null);
  const narrowField = useRef<HTMLInputElement>(null);

  const graph = flows.useFlowGraph();
  const plugins = flows.usePlugins();
  const flow = search.flow && graph.flows.some((item) => item.file === search.flow) ? search.flow : "";
  const color: Color = search.color && search.color in COLORS ? (search.color as Color) : "status";
  const [extra, setExtra] = useState<string[]>([]);
  const primary = search.node && graph.byName[search.node] ? search.node : undefined;
  const selected = useMemo(
    () => (primary ? [primary, ...extra.filter((name) => name !== primary && graph.byName[name])] : []),
    [primary, extra, graph],
  );
  const node = primary ? graph.byName[primary] : undefined;

  const check = flows.useCheck();
  const states = useNodeStates();
  const { newest, run } = useLiveRun();
  const changes = useBranchChanges(color === "changes");
  const [collapsed, setCollapsed] = useStored<string[]>(`collapsed:${project}`, []);
  const [folds, setFolds] = useStored<Fold[]>(`folds:${project}`, []);
  const [vertical, setVertical] = useStored("flow-direction-down", false);
  /** The pane on the right, and which of its two tabs is in front. */
  const [inspector, setInspector] = useStored("inspector", true);
  const [side, setSide] = useStored<"inspector" | "assistant">("side-pane", "inspector");
  const [drawer, setDrawer] = useState<"preview" | "problems" | null>(null);
  const [saving, setSaving] = useState(false);
  const [branching, setBranching] = useState(false);
  const [build, setBuild] = useState<BuildRequest | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [freshNote, setFreshNote] = useState<string>();
  const [typing, setTyping] = useState<Typing | null>(null);
  const [replacing, setReplacing] = useState<Replacing | null>(null);
  const [deleting, setDeleting] = useState<string[] | null>(null);
  const [cutting, setCutting] = useState<Wire | null>(null);
  const [naming, setNaming] = useState<Naming | null>(null);
  const [searching, setSearching] = useState(false);

  const wanted: Wanted = { text: search.q ?? "", filters: filtersRead(search.state) };
  const { found, counts } = useFind(graph, flow, { check: check.data, states, run }, wanted);
  const folded = useMemo(() => foldsRead(graph, folds, flow), [graph, folds, flow]);
  const {
    cards: plain,
    edges,
    notes,
    legend,
  } = useMemo(
    () =>
      cardsBuild({
        graph,
        flow,
        check: check.data,
        states,
        run,
        color,
        found,
        selected,
        collapsed,
        folded,
        changes,
      }),
    [graph, flow, check.data, states, run, color, found, selected, collapsed, folded, changes],
  );
  const { due, dismiss } = useRenames(graph, check.data, states);
  const known = { schemas: check.data?.schemas ?? {}, ops: check.data?.ops ?? {} };
  const problems = [
    ...Object.entries(graph.broken).map(([file, item]) => ({
      severity: "error" as const,
      message: item.message,
      file,
      line: item.line,
      node: null,
      field: "",
      code: "syntax",
    })),
    ...(check.data?.diagnostics ?? []),
  ];
  const broken = Object.entries(graph.broken).find(([file]) => !flow || file === flow);
  const errors = problems.filter((item) => item.severity === "error");
  const dirty = flows.changedFiles(base, files);
  const stale = check.data ? Object.values(check.data.steps).filter((step) => !step.settled).length : 0;
  const names = graph.nodes.map((item) => item.name);
  const writeTo = flow || node?.file || graph.flows[0]?.file || "flows/main.yaml";
  const assistant = useAssistant({
    open: inspector && side === "assistant",
    flow,
    file: writeTo,
    selected,
    problems: errors.map((item) => `${item.node ?? item.file}: ${item.message}`),
  });
  const asking = !assistant.denied && side === "assistant";
  // A question that did not begin in the chat, such as the one about a failed run.
  const hand = useHandover((state) => state.hand);
  const handed = useHandover((state) => state.waiting?.project === project && state.waiting.env === env);
  useEffect(() => {
    if (!handed) return;
    setInspector(true);
    setSide("assistant");
    // oxlint-disable-next-line react/exhaustive-deps
  }, [handed]);
  const cards = useMemo(
    () => plain.map((card) => (assistant.touched.includes(card.id) ? { ...card, touched: true } : card)),
    [plain, assistant.touched],
  );

  // What was picked in the command bar or in a list of problems has to be on the canvas.
  useEffect(() => {
    if (!primary) return;
    const kept = foldsReveal(graph, folds, primary);
    if (kept.length < folds.length) setFolds(kept);
    const open = collapsed.filter((group) => !membersOf(graph, flow, group).includes(primary));
    if (open.length < collapsed.length) setCollapsed(open);
    // Only another selection brings something back. To hide it again is up to the person.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [primary]);

  const select = (ids: string[]) => {
    const boxes = ids.find((id) => id.startsWith("box:"));
    if (boxes) return setCollapsed(collapsed.filter((group) => group !== boxes.slice(4)));
    const stub =
      ids.length === 1 && flow && graph.byName[ids[0] ?? ""]?.file !== flow ? graph.byName[ids[0] ?? ""] : undefined;
    setExtra(ids.slice(1));
    return set({ node: ids[0], ...(stub ? { flow: stub.file } : {}) });
  };
  const hits = found?.hits ?? [];
  const at = hits.findIndex((hit) => hit.node === primary);
  /** To another hit. The one that is selected says where the search is. */
  const step = (by: 1 | -1) => {
    const next = at < 0 ? (by > 0 ? 0 : hits.length - 1) : (at + by + hits.length) % hits.length;
    const hit = hits[next];
    if (!hit) return;
    select([hit.node]);
    canvas.current?.center(hit.node);
  };
  const find = (filters?: Filter[]) => {
    setSearching(true);
    if (filters) set({ state: filters.join() });
    // The bar with the field of a narrow canvas is drawn by the next frame.
    else
      requestAnimationFrame(() =>
        [wideField.current, narrowField.current].find((field) => field?.offsetParent)?.focus(),
      );
  };
  const findEnd = () => {
    setSearching(false);
    set({ q: undefined, state: undefined });
  };
  const open = (name: string) => {
    const target = graph.byName[name];
    if (target?.typed && !locked) return setTyping({ node: name, table: flows.tableOf(target.value.values) });
    const own = target?.type === "python" && target.value.code !== undefined;
    if (
      target?.role === "transform" &&
      (target.type === "query" || target.type === "sql" || flows.isSingle(target.type) || own)
    ) {
      return void navigate({ to: "/projects/$project/edit/$node", params: { project, node: name }, search: { env } });
    }
    if (target?.role === "transform" && (target.type === "python" || target.type === "train_python")) {
      const file = `${textOf(target.value.function).split(":")[0]?.replaceAll(".", "/")}.py`;
      return void navigate({ to: "/projects/$project/files", params: { project }, search: { env, path: file } });
    }
    setSide("inspector");
    return setInspector(true);
  };
  /** The dataset that a new transform reads first: the selected one, or what the selected transform writes. */
  const last = node?.role === "dataset" ? node : graph.byName[node?.outputs.find((slot) => slot.data)?.data ?? ""];
  const next = last && flows.isReadable(last) ? last : undefined;
  const reading = selected.length === 1 ? next : undefined;
  const add = (choice: Addition, given?: Pending) => {
    if (choice === "table") return setTyping(typingNew());
    const created =
      choice === "dataset"
        ? flows.datasetCreate(files, writeTo)
        : given?.edge
          ? flows.transformInsert(files, choice, given.edge)
          : flows.transformCreate(files, writeTo, choice, given?.from ?? reading?.name);
    // Who may not write code can still run a function of the project.
    const functionOnly = choice === "python" && allowed("code:write");
    canvas.current?.expect(created.name, given?.from, given?.at);
    edit(() => (functionOnly ? flows.codeSwitch(created.files, created.name, false) : created.files));
    set({ node: created.name });
    setExtra([]);
    return setInspector(true);
  };
  const copy = () => {
    void navigator.clipboard.writeText(flows.nodesCopy(files, selected));
    toast.success(t`${plural(selected.length, { one: "# node", other: "# nodes" })} copied as YAML`);
  };
  const paste = async (text?: string) => {
    const pasted = flows.nodesPaste(files, writeTo, text ?? (await navigator.clipboard.readText()));
    if (!pasted.names.length) return toast.error(t`The clipboard holds no datasets or transforms`);
    edit(() => pasted.files);
    setExtra(pasted.names.slice(1));
    return set({ node: pasted.names[0] });
  };
  const remove = (gone: string[]) => {
    edit((before) => flows.nodesDelete(before, gone));
    setExtra([]);
    set({ node: undefined });
  };
  const tableSave = (name: string, table: flows.Table) => {
    const values = flows.tableWrite(table);
    edit((before) =>
      graph.byName[name]
        ? flows.nodeSet(before, name, ["values"], values)
        : flows.datasetAdd(before, writeTo, name, { values }),
    );
    set({ node: name });
  };
  /** A note about a node, or about nothing in particular. A place counts for this browser only. */
  const note = (near?: string, place?: Point) => {
    // It belongs to the flow that is open, also when it is about a node of another one.
    const file = flow || (graph.byName[near ?? ""]?.file ?? writeTo);
    const created = flows.noteAdd(files, file, { text: "", near });
    edit(() => created.files);
    setFreshNote(created.id);
    if (place) canvas.current?.put(created.id, place);
  };
  const fold = (name: string, side: Side) => {
    const item = foldOf(name, side);
    setFolds(folds.includes(item) ? folds.filter((other) => other !== item) : [...folds, item]);
  };
  const collapse = (groups: string[]) => {
    // A group with the selection in it would open again at once.
    if (primary && groups.some((group) => membersOf(graph, flow, group).includes(primary))) select([]);
    setCollapsed([...new Set([...collapsed, ...groups])]);
  };
  const groups = groupsOf(graph, flow);
  /** Gives a group another path, or its members to the group around it. What is collapsed stays so. */
  const regroup = (group: string, to: string | undefined) => {
    const members = membersOf(graph, flow, group).flatMap((name) => graph.byName[name] ?? []);
    edit((before) => flows.groupMove(before, members, group, to));
    setCollapsed(flows.collapsedMove(collapsed, group, to));
  };
  /** Takes nodes out of their groups, each into the one around it. */
  const ungroup = (names: string[]) => {
    const frames = framesIn(graph, flow);
    edit((before) =>
      names.reduce((result, name) => flows.nodesGroup(result, [name], frames.get(name)?.at(-2)), before),
    );
  };
  const closed = groups.filter((group) => collapsed.includes(group));
  const expand = () => setCollapsed(collapsed.filter((group) => !groups.includes(group)));
  /** Leaves out of a build what a build runs, or takes it in again when none of it is part of one. */
  const switchOf = (names: string[]) => {
    const steps = flows.transformsOf(graph, names);
    const on = steps.length > 0 && steps.every((name) => !graph.byName[name]?.enabled);
    return {
      on,
      blocked: locked ?? (steps.length ? undefined : t`Nothing here runs in a build. Disable what reads it`),
      run: () => edit((before) => flows.nodesEnable(before, steps, on)),
    };
  };
  const exportAs = (kind: Export) => {
    const picture = canvas.current?.picture();
    if (!picture) return void toast.error(t`The canvas is still being drawn. Try again in a moment`);
    const name = `${project}-${flow ? flows.flowName(flow).replaceAll("/", "-") : "flows"}`;
    const page = (svg: string) => documentOf({ project, env, flow, graph, check: check.data, states, picture: svg });
    exportSave(kind, name, picture, page).catch((error: unknown) => toast.error(errorText(error)));
  };
  const upload = useMutation({
    ...uploadCreateMutation(),
    onSuccess: async ({ name }) => {
      await client.invalidateQueries({ queryKey: uploadListQueryKey({ path }) });
      const title = flows.nameFree(
        name
          .replace(/\.[^.]+$/, "")
          .toLowerCase()
          .replace(/[^a-z0-9_]+/g, "_")
          .replace(/^[^a-z]+/, "") || "data",
        names,
      );
      edit((before) => flows.datasetAdd(before, writeTo, title, { connection: "project", path: name }));
      set({ node: title });
      toast.success(t`${name} is uploaded and added as a dataset`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const drop = (event: DragEvent) => {
    event.preventDefault();
    if (locked) return toast.error(locked);
    const accepted = [...event.dataTransfer.files].filter((file) => DATA_FILE.test(file.name));
    if (!accepted.length) return toast.error(t`Drop a data file, such as Parquet, CSV or Excel`);
    for (const file of accepted) upload.mutate({ path, body: { file } });
    return undefined;
  };
  // What was copied elsewhere: nodes as YAML, or the cells of a spreadsheet.
  const pasted = (event: globalThis.ClipboardEvent) => {
    const target = event.target;
    const field =
      target instanceof HTMLElement && target.closest("input,textarea,[contenteditable=true],.monaco-editor");
    if (field || locked || document.querySelector("[role=dialog],[role=alertdialog],[role=menu]")) return;
    const text = event.clipboardData?.getData("text/plain") ?? "";
    if (flows.isTable(text)) {
      event.preventDefault();
      setTyping(typingNew(flows.tableRead(flows.cellsParse(text).slice(0, flows.MOST_ROWS + 1))));
    } else if (text.trim()) void paste(text);
  };
  const onPaste = useRef(pasted);
  onPaste.current = pasted;
  useEffect(() => {
    const listen = (event: globalThis.ClipboardEvent) => onPaste.current(event);
    window.addEventListener("paste", listen);
    return () => window.removeEventListener("paste", listen);
  }, []);
  const move = (key: "left" | "right" | "up" | "down") => {
    if (!node) return select(names.slice(0, 1));
    const [side, other] = key === "left" ? (["target", "source"] as const) : (["source", "target"] as const);
    const siblings = graph.nodes.filter((item) => !flow || item.file === flow).map((item) => item.name);
    const next =
      key === "left" || key === "right"
        ? graph.edges.find((item) => item[side] === node.name)?.[other]
        : siblings[(siblings.indexOf(node.name) + (key === "down" ? 1 : siblings.length - 1)) % siblings.length];
    return next ? select([next]) : undefined;
  };

  /** Shows the assistant, or the canvas alone when it is there already. */
  const assist = () => {
    setInspector(!(inspector && asking));
    setSide("assistant");
  };
  const none = selected.length ? undefined : t`Select a dataset or a transform first`;
  const buildTargets = (targets: string[], title?: string) => setBuild({ targets, ...(title ? { title } : {}) });
  /** A plus at the end of a target asks for everything that comes after it as well. */
  const buildAfter = (
    names: string[],
    title = names.length > 3 ? plural(names.length, { one: "# node", other: "# nodes" }) : names.join(", "),
  ) =>
    buildTargets(
      names.map((name) => `${name}+`),
      names.length === 1 ? t`${title} and everything after it` : t`${title} and everything after them`,
    );
  const toggle = switchOf(selected);
  const canvasCommand = (command: Omit<Command, "where">): Command => ({ ...command, where: "canvas" });
  useCommands([
    {
      id: "flow:save",
      title: t`Save`,
      group: "Flow",
      shortcut: "mod+s",
      run: () => setSaving(true),
      disabled: locked ?? (dirty.length ? undefined : t`Nothing to save`),
    },
    {
      id: "flow:undo",
      title: t`Undo`,
      group: "Flow",
      shortcut: "mod+z",
      run: undo,
      disabled: past.length ? undefined : t`Nothing to undo`,
    },
    {
      id: "flow:redo",
      title: t`Redo`,
      group: "Flow",
      shortcut: "mod+shift+z",
      run: redo,
      disabled: future.length ? undefined : t`Nothing to redo`,
    },
    {
      id: "flow:build",
      title: t`Build everything that is stale`,
      group: "Flow",
      run: () => buildTargets([]),
      disabled: allowed("run:read"),
    },
    { id: "flow:new", title: t`New flow`, group: "Flow", run: () => setNaming({ kind: "flow" }), disabled: locked },
    { id: "add:dataset", title: t`Add a dataset`, group: "Flow", run: () => add("dataset"), disabled: locked },
    {
      id: "add:table",
      title: t`Type or paste a small table`,
      group: "Flow",
      run: () => add("table"),
      disabled: locked,
    },
    canvasCommand({
      id: "add:note",
      title: t`Add a note`,
      group: "Flow",
      shortcut: "n",
      keywords: ["comment", "annotation", "remark"],
      run: () => note(primary),
      disabled: locked ?? (graph.nodes.length ? undefined : t`Start with a dataset`),
    }),
    canvasCommand({
      id: "column:replace",
      title: t`Find and replace a column`,
      group: "Flow",
      shortcut: "r",
      keywords: ["rename"],
      run: () => setReplacing({ kind: "find", column: "" }),
      disabled: locked,
    }),
    ...(Object.keys(EXPORTS) as Export[]).map((kind) => ({
      id: `export:${kind}`,
      title: t`Export: ${EXPORTS[kind]}`,
      group: "Flow",
      run: () => exportAs(kind),
      disabled: graph.nodes.length ? undefined : t`Nothing on the canvas`,
    })),
    ...[...flows.TRANSFORM_TYPES, ...plugins.map((plugin) => plugin.type)].map((type) => ({
      id: `add:${type}`,
      title: t`Add a ${type} transform`,
      group: "Flow",
      run: () => add(type),
      disabled: locked,
    })),
    canvasCommand({
      id: "flow:add",
      title: t`Add a transform after the selection`,
      group: "Flow",
      shortcut: "a",
      run: () => canvas.current && setPending(next ? { from: next.name } : {}),
      disabled: locked ?? (graph.nodes.length ? undefined : t`Start with a dataset`),
    }),
    canvasCommand({
      id: "node:preview",
      title: t`Preview the selection`,
      group: "Selection",
      shortcut: "p",
      run: () => setDrawer(drawer === "preview" ? null : "preview"),
      disabled: none,
    }),
    canvasCommand({
      id: "node:build",
      title: t`Build the selection`,
      group: "Selection",
      shortcut: "b",
      run: () => buildTargets(selected),
      disabled: none ?? allowed("run:read"),
    }),
    canvasCommand({
      id: "node:build-after",
      title: t`Build the selection and everything after it`,
      group: "Selection",
      shortcut: "shift+b",
      run: () => buildAfter(selected),
      disabled: none ?? allowed("run:read"),
    }),
    canvasCommand({
      id: "node:enable",
      title: toggle.on ? t`Enable the selection` : t`Disable the selection`,
      group: "Selection",
      shortcut: "d",
      keywords: ["skip", "deactivate"],
      run: toggle.run,
      disabled: none ?? toggle.blocked,
    }),
    ...(["before", "after"] as const).map((side) =>
      canvasCommand({
        id: `view:hide-${side}`,
        title: foldTitle(side, Boolean(node && folds.includes(foldOf(node.name, side)))),
        group: "View",
        shortcut: side === "before" ? "[" : "]",
        run: () => node && fold(node.name, side),
        disabled: none,
      }),
    ),
    {
      id: "view:show-all",
      title: t`Show everything that is hidden`,
      group: "View",
      run: () => setFolds([]),
      disabled: folded.hidden.size ? undefined : t`Nothing is hidden`,
    },
    {
      id: "view:collapse",
      title: t`Collapse all groups`,
      group: "View",
      run: () => collapse(groups),
      disabled: groups.length > closed.length ? undefined : t`No group is open`,
    },
    {
      id: "view:expand",
      title: t`Expand all groups`,
      group: "View",
      run: expand,
      disabled: closed.length ? undefined : t`No group is collapsed`,
    },
    canvasCommand({
      id: "node:open",
      title: t`Open the full editor`,
      group: "Selection",
      shortcut: "enter",
      run: () => node && open(node.name),
      disabled: none,
    }),
    {
      id: "node:duplicate",
      title: t`Duplicate`,
      group: "Selection",
      shortcut: "mod+d",
      run: () => void paste(flows.nodesCopy(files, selected)),
      disabled: locked ?? none,
    },
    { id: "node:copy", title: t`Copy as YAML`, group: "Selection", run: copy, disabled: none },
    { id: "node:paste", title: t`Paste`, group: "Flow", run: () => void paste(), disabled: locked },
    {
      id: "node:rename",
      title: t`Rename`,
      group: "Selection",
      run: () => node && setNaming({ kind: "rename", node: node.name }),
      disabled: locked ?? none,
    },
    {
      id: "node:group",
      title: t`Group the selection`,
      group: "Selection",
      shortcut: "mod+g",
      run: () => setNaming({ kind: "group", nodes: selected }),
      disabled: locked ?? none,
    },
    canvasCommand({
      id: "node:delete",
      title: t`Delete`,
      group: "Selection",
      shortcut: "delete",
      run: () => setDeleting(selected),
      disabled: locked ?? none,
    }),
    canvasCommand({
      id: "view:search",
      title: t`Search on the canvas`,
      group: "View",
      shortcut: "/",
      keywords: ["find", "filter", "failed", "stale", "disabled", "warnings"],
      run: () => find(),
    }),
    canvasCommand({
      id: "view:fit",
      title: t`Fit the graph`,
      group: "View",
      shortcut: "f",
      run: () => canvas.current?.fit(),
    }),
    canvasCommand({
      id: "view:fit-selection",
      title: t`Fit the selection`,
      group: "View",
      shortcut: "shift+f",
      run: () => canvas.current?.fit(selected),
      disabled: none,
    }),
    canvasCommand({
      id: "view:yaml",
      title: t`Show or hide the YAML`,
      group: "View",
      shortcut: "y",
      run: () => set({ yaml: !search.yaml }),
    }),
    canvasCommand({
      id: "view:assistant",
      title: t`Show or hide the assistant`,
      group: "View",
      shortcut: "i",
      keywords: ["ai", "chat", "language model"],
      run: assist,
      disabled: assistant.denied,
    }),
    canvasCommand({
      id: "view:clear",
      title: t`Clear the selection`,
      group: "View",
      shortcut: "escape",
      run: () => select([]),
    }),
    ...(["left", "right", "up", "down"] as const).map((key) =>
      canvasCommand({
        id: `move:${key}`,
        title: {
          left: t`Select what it comes from`,
          right: t`Select what comes from it`,
          up: t`Select the node above`,
          down: t`Select the node below`,
        }[key],
        group: "View",
        shortcut: `arrow${key}`,
        run: () => move(key),
      }),
    ),
  ]);

  const status = node ? statusOf(node, { check: check.data, states, run }) : undefined;
  /** What a deletion takes along, and the transforms that read it and stay. */
  const removal = (gone: string[]) => {
    const all = flows.deletionOf(graph, gone);
    const readers = graph.edges.filter((edge) => all.includes(edge.source) && !all.includes(edge.target));
    return {
      along: all.filter((name) => !gone.includes(name)),
      readers: [...new Set(readers.map((edge) => edge.target))],
    };
  };
  const page = node?.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node";
  const previewable = node && (node.role === "dataset" ? node.kind !== "model" : flows.isLazy(node.type));

  const entry = (
    Icon: LucideIcon,
    title: string,
    action: () => void,
    options: { blocked?: string | undefined; keys?: string; danger?: boolean } = {},
  ) => (
    <DropdownMenuItem
      onSelect={action}
      disabled={Boolean(options.blocked)}
      variant={options.danger ? "destructive" : "default"}
      title={options.blocked}
    >
      <Icon /> {title}
      {options.keys && <DropdownMenuShortcut>{options.keys}</DropdownMenuShortcut>}
    </DropdownMenuItem>
  );
  const menuItems = (
    <DropdownMenuContent align="start" className="w-64">
      {entry(Table2Icon, t`Preview`, () => setDrawer("preview"), { keys: "P", blocked: allowed("dataset:preview") })}
      {entry(PlayIcon, t`Build`, () => buildTargets(selected), { keys: "B", blocked: allowed("run:read") })}
      {entry(StepForwardIcon, t`Build with everything after`, () => buildAfter(selected), {
        keys: "⇧B",
        blocked: allowed("run:read"),
      })}
      {entry(toggle.on ? PowerIcon : PowerOffIcon, toggle.on ? t`Enable` : t`Disable`, toggle.run, {
        keys: "D",
        blocked: toggle.blocked,
      })}
      {node?.role === "transform" &&
        (flows.isSingle(node.type) || ["query", "sql", "python", "train_python"].includes(node.type)) &&
        entry(SquarePenIcon, t`Open the full editor`, () => open(node.name), { keys: "↵" })}
      {node?.role === "dataset" && (
        <DropdownMenuItem asChild>
          <Link to={page} params={{ project, node: node.name }} search={{ env }}>
            <ExternalLinkIcon /> {node.kind === "model" ? t`Open the model` : t`Open the data`}
          </Link>
        </DropdownMenuItem>
      )}
      <DropdownMenuSeparator />
      {selected.length === 1 &&
        node &&
        (["before", "after"] as const).map((side) => {
          const away = folds.includes(foldOf(node.name, side));
          const nothing = !flows.reach(graph, node.name, side === "before" ? "upstream" : "downstream").size;
          return (
            <Fragment key={side}>
              {entry(away ? EyeIcon : EyeOffIcon, foldTitle(side, away), () => fold(node.name, side), {
                keys: side === "before" ? "[" : "]",
                blocked: nothing ? (side === "before" ? t`Nothing is before it` : t`Nothing is after it`) : undefined,
              })}
            </Fragment>
          );
        })}
      {selected.length === 1 &&
        entry(StickyNoteIcon, t`Add a note`, () => note(primary), { keys: "N", blocked: locked })}
      <DropdownMenuSeparator />
      {selected.length === 1 &&
        node &&
        entry(PencilIcon, t`Rename`, () => setNaming({ kind: "rename", node: node.name }), { blocked: locked })}
      {entry(CopyIcon, t`Duplicate`, () => void paste(flows.nodesCopy(files, selected)), {
        keys: "⌘D",
        blocked: locked,
      })}
      {entry(FileTextIcon, t`Copy as YAML`, copy)}
      {entry(
        BoxSelectIcon,
        t({ message: "Group", context: "verb" }),
        () => setNaming({ kind: "group", nodes: selected }),
        {
          keys: "⌘G",
          blocked: locked,
        },
      )}
      {selected.some((name) => graph.byName[name]?.value.group) &&
        entry(BoxSelectIcon, t`Ungroup`, () => ungroup(selected), { blocked: locked })}
      {entry(FolderInputIcon, t`Move to a new flow`, () => setNaming({ kind: "move", nodes: selected }), {
        blocked: locked,
      })}
      <DropdownMenuSeparator />
      {entry(Trash2Icon, t`Delete`, () => setDeleting(selected), { keys: "⌫", blocked: locked, danger: true })}
    </DropdownMenuContent>
  );
  /** What can be done with a group, or with a flow where all of them are shown. */
  const groupItems = (group: string) => {
    const members = membersOf(graph, flow, group);
    const frames = framesIn(graph, flow).get(members[0] ?? "") ?? [];
    const around = frames[frames.indexOf(group) - 1];
    const all = switchOf(members);
    const file = flow ? undefined : graph.flows.find((item) => flows.flowName(item.file) === group)?.file;
    return (
      <DropdownMenuContent align="start" className="w-64">
        {collapsed.includes(group)
          ? entry(FoldHorizontalIcon, t`Expand`, () => setCollapsed(collapsed.filter((item) => item !== group)))
          : entry(FoldHorizontalIcon, t`Collapse`, () => collapse([group]))}
        {file && entry(WorkflowIcon, t`Open the flow`, () => set({ flow: file, node: undefined }))}
        <DropdownMenuSeparator />
        {entry(PlayIcon, t`Build`, () => buildTargets(file ? [file] : members, group), {
          blocked: allowed("run:read"),
        })}
        {entry(StepForwardIcon, t`Build with everything after`, () => buildAfter(members, group), {
          blocked: allowed("run:read"),
        })}
        {entry(all.on ? PowerIcon : PowerOffIcon, all.on ? t`Enable` : t`Disable`, all.run, { blocked: all.blocked })}
        {flow && (
          <>
            <DropdownMenuSeparator />
            {entry(PencilIcon, t`Rename or move`, () => setNaming({ kind: "regroup", group }), { blocked: locked })}
            {entry(BoxSelectIcon, t`Ungroup`, () => regroup(group, around), { blocked: locked })}
          </>
        )}
      </DropdownMenuContent>
    );
  };
  const placeItems = ({ place, near }: Menu) => (
    <DropdownMenuContent align="start" className="w-64">
      {entry(StickyNoteIcon, near ? t`Add a note beside ${near}` : t`Add a note here`, () => note(near, place), {
        blocked: locked,
      })}
      {entry(
        WorkflowIcon,
        t`Add a transform here`,
        () => setPending(next ? { from: next.name, at: place } : { at: place }),
        {
          blocked: locked,
        },
      )}
      {entry(KeyboardIcon, t`Type a small table`, () => add("table"), { blocked: locked })}
      <DropdownMenuSeparator />
      {entry(FoldHorizontalIcon, t`Collapse all groups`, () => collapse(groups), {
        blocked: groups.length > closed.length ? undefined : t`No group is open`,
      })}
      {entry(EyeIcon, t`Show everything that is hidden`, () => setFolds([]), {
        blocked: folded.hidden.size ? undefined : t`Nothing is hidden`,
      })}
    </DropdownMenuContent>
  );
  const nodeMenu = (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t`Actions`}>
          <MoreHorizontalIcon />
        </Button>
      </DropdownMenuTrigger>
      {menuItems}
    </DropdownMenu>
  );

  const canvasView = (
    <div className="relative h-full min-h-0" onDragOver={(event) => event.preventDefault()} onDrop={drop}>
      {graph.nodes.length === 0 ? (
        <EmptyFlow
          locked={locked}
          onAdd={() => add("dataset")}
          onBranch={() => setBranching(true)}
          onType={() => add("table")}
          onUpload={(file) => upload.mutate({ path, body: { file } })}
          onDescribe={assistant.denied ? undefined : assist}
        />
      ) : (
        <FlowCanvas
          ref={canvas}
          graphId={`${project}@${branch}|${flow}|${collapsed.join()}|${folds.join()}`}
          positionsKey={`positions:${project}|${flow}`}
          cards={cards}
          edges={edges}
          notes={notes}
          freshNote={freshNote}
          selected={selected}
          direction={vertical ? "DOWN" : "RIGHT"}
          editable={!locked && !broken}
          onSelect={select}
          onOpen={open}
          onMenu={(id, at) => {
            if (id.startsWith("box:")) return setMenu({ at, group: id.slice(4) });
            if (!graph.byName[id]) return undefined;
            if (!selected.includes(id)) select([id]);
            return setMenu({ at });
          }}
          onPaneMenu={(at, place, near) => setMenu({ at, place, near: near && graph.byName[near] ? near : undefined })}
          onGroupMenu={(group, at) => setMenu({ at, group })}
          onGroupToggle={(group) => collapse([group])}
          onUnfold={fold}
          onNoteChange={(id, change) => {
            // From now on it is a note like any other, which stays closed when the canvas is drawn anew.
            setFreshNote(undefined);
            edit((before) => flows.noteSet(before, id, change));
          }}
          onNoteDelete={(id) => edit((before) => flows.noteDelete(before, id))}
          {...(flow
            ? {}
            : {
                onGroupOpen: (group: string) =>
                  set({ flow: graph.flows.find((item) => flows.flowName(item.file) === group)?.file, node: undefined }),
              })}
          onConnect={(data, transform, port) => edit((before) => flows.edgeAdd(before, data, transform, port))}
          onConnectNew={(from, at) => setPending({ from, ...(at ? { at } : {}) })}
          onInsert={(edge, at) => setPending({ at, edge })}
          draft={
            pending
              ? {
                  from: pending.from,
                  at: pending.at,
                  onWire: Boolean(pending.edge),
                  picker: (
                    <AddPicker
                      source={graph.byName[pending.from ?? pending.edge?.source ?? ""]}
                      onPick={(choice) => {
                        setPending(null);
                        add(choice, pending);
                      }}
                    />
                  ),
                }
              : undefined
          }
          onDraftClose={() => setPending(null)}
          onEdgesDelete={(edge) => setCutting(edge)}
          connectionProblem={(source, target, port) => flows.connectionProblem(graph, source, target, port)}
          onRefused={(reason) => toast.error(reason)}
          notice={
            broken ? (
              <button
                type="button"
                className="flex items-center gap-2 rounded-lg border bg-popover px-3 py-1.5 text-sm shadow-xs hover:bg-accent"
                onClick={() => set({ flow: broken[0], yaml: true })}
              >
                <TriangleAlertIcon className="size-4 shrink-0 text-destructive-ink" />
                <span title={`${broken[0]}: ${broken[1].message}`}>
                  <Trans>Syntax error on line {broken[1].line}. This is the last valid state</Trans>
                </span>
              </button>
            ) : due && !locked ? (
              <div className="flex items-center gap-3 rounded-lg border bg-popover px-3 py-1.5 text-sm shadow-xs">
                <span>
                  <Trans>
                    In <span className="font-mono text-[0.8125rem]">{due.dataset}</span>,{" "}
                    <span className="font-mono text-[0.8125rem]">{due.from}</span> is now{" "}
                    <span className="font-mono text-[0.8125rem]">{due.to}</span>.
                  </Trans>{" "}
                  <Plural
                    value={due.edits.length}
                    one="# place after it has the old name"
                    other="# places after it have the old name"
                  />
                </span>
                <Button
                  size="xs"
                  onClick={() =>
                    setReplacing({
                      kind: "carry",
                      dataset: due.dataset,
                      column: due.from,
                      to: due.to,
                      known: due.known,
                    })
                  }
                >
                  <Trans>Update</Trans>
                </Button>
                <IconButton label={t`Leave them as they are`} size="icon-xs" onClick={() => dismiss(due)}>
                  <XIcon />
                </IconButton>
              </div>
            ) : (
              locked && (
                <div className="flex items-center gap-3 rounded-lg border bg-popover px-3 py-1.5 text-sm shadow-xs">
                  <LockIcon className="size-4 text-muted-foreground" />
                  <span>{isMain ? t`main is read-only` : locked}</span>
                  {!allowed("flow:write") && (
                    <Button size="xs" variant="outline" onClick={() => setBranching(true)}>
                      <Trans>Edit on a branch</Trans>
                    </Button>
                  )}
                </div>
              )
            )
          }
          status={
            <div className="flex gap-1.5">
              {newest && (
                <Link
                  to="/projects/$project/runs/$run"
                  params={{ project, run: newest.id }}
                  search={{ env }}
                  title={t`Started ${ago(newest.created_at)}`}
                >
                  <RunBadge status={newest.status} />
                </Link>
              )}
              {stale > 0 && (
                <button type="button" title={t`Find what is stale`} onClick={() => find(["stale"])}>
                  <StatusBadge tone="warning">{t`${stale} stale`}</StatusBadge>
                </button>
              )}
              {folded.hidden.size > 0 && (
                <button type="button" title={t`Show everything that is hidden`} onClick={() => setFolds([])}>
                  <StatusBadge tone="neutral">{t`${folded.hidden.size} hidden`}</StatusBadge>
                </button>
              )}
            </div>
          }
          above={
            (legend.length > 0 || searching || found) && (
              <div className="flex flex-col items-center gap-2">
                {legend.length > 0 && (
                  <div className="flex gap-3 rounded-lg border bg-popover px-3 py-1 text-xs shadow-xs">
                    {legend.map(([name, tint]) => (
                      <span key={name} className="flex items-center gap-1.5">
                        <span className="size-3 rounded-sm border" style={{ background: tint }} /> {name}
                      </span>
                    ))}
                  </div>
                )}
                {(searching || found) && (
                  <FindBar
                    wanted={wanted}
                    found={found}
                    counts={counts}
                    at={at}
                    fieldRef={narrowField}
                    onText={(text) => set({ q: text || undefined })}
                    onFilters={(filters) => set({ state: filters.join() || undefined })}
                    onStep={step}
                    onEverywhere={() => set({ flow: undefined })}
                    onClose={findEnd}
                  />
                )}
              </div>
            )
          }
          toolbar={
            <Toolbar
              locked={locked}
              source={reading}
              canUndo={past.length > 0}
              canRedo={future.length > 0}
              color={color}
              vertical={vertical}
              find={{
                text: wanted.text,
                onText: (text) => set({ q: text || undefined }),
                onOpen: () => (searching ? undefined : find()),
                onStep: step,
                onClose: findEnd,
              }}
              searchRef={wideField}
              groups={groups.length > closed.length}
              collapsed={closed.length > 0}
              hidden={folded.hidden.size}
              onAdd={(type) => add(type)}
              onNote={() => note(primary)}
              onReplace={() => setReplacing({ kind: "find", column: "" })}
              onCollapse={() => collapse(groups)}
              onExpand={expand}
              onUnhide={() => setFolds([])}
              onExport={exportAs}
              onUndo={undo}
              onRedo={redo}
              onTidy={() => canvas.current?.tidy()}
              onColor={(next) => set({ color: next === "status" ? undefined : next })}
              onDirection={() => setVertical(!vertical)}
            />
          }
        />
      )}
    </div>
  );
  const yamlFile = flow || node?.file || graph.flows[0]?.file;
  const yamlView = yamlFile && (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-12 shrink-0 items-center border-b bg-card px-4 font-mono text-[0.8125rem]">{yamlFile}</div>
      <Suspense fallback={<Skeleton className="m-4 h-40" />}>
        <CodeEditor
          key={yamlFile}
          path={yamlFile}
          value={files[yamlFile] ?? ""}
          readOnly={Boolean(locked)}
          line={
            node?.file === yamlFile
              ? (files[yamlFile] ?? "").split("\n").findIndex((line) => line.startsWith(`  ${node.name}:`)) + 1
              : undefined
          }
          onLine={(line) => {
            const above = (files[yamlFile] ?? "").split("\n").slice(0, line).toReversed();
            const name = above.map((text) => /^ {2}([a-z][a-z0-9_]*):/.exec(text)?.[1]).find(Boolean);
            if (name && name !== primary && graph.byName[name]) select([name]);
          }}
          onChange={(text) => edit((before) => ({ ...before, [yamlFile]: text }), `yaml.${yamlFile}`)}
          markers={problems
            .filter((item) => item.file === yamlFile)
            .map((item) => ({ line: item.line, message: item.message, severity: item.severity }))}
        />
      </Suspense>
    </div>
  );
  const inspectorView = (
    <Inspector
      node={node}
      graph={graph}
      flow={flow}
      selected={selected.length}
      status={status}
      state={node ? states[node.name] : undefined}
      check={check.data}
      locked={locked ?? (node && graph.broken[node.file] ? t`Fix the syntax error in ${node.file} first` : undefined)}
      tab={search.tab}
      onTab={(tab) => set({ tab })}
      onClose={assistant.denied ? () => setInspector(false) : undefined}
      onRename={() => node && setNaming({ kind: "rename", node: node.name })}
      onColumnRename={(column) => node && setReplacing({ kind: "rename", dataset: node.name, column })}
      onDescribe={assistant.denied ? undefined : (text) => hand({ project, env, text, goesOn: false })}
      menu={nodeMenu}
    />
  );
  const assistantView = (
    <AssistantPane
      assistant={assistant}
      graph={graph}
      selected={selected}
      failed={newest?.status === "failed"}
      onPick={(name) => select([name])}
    />
  );
  const sideView = assistant.denied ? (
    inspectorView
  ) : (
    <div className="flex h-full min-h-0 flex-col bg-card">
      <div className="flex h-12 shrink-0 items-center gap-2 border-b px-4">
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          value={side}
          onValueChange={(value) => value && setSide(value as "inspector" | "assistant")}
          aria-label={t`What the pane shows`}
        >
          <ToggleGroupItem value="inspector">
            <Trans>Inspector</Trans>
          </ToggleGroupItem>
          <ToggleGroupItem value="assistant">
            <SparklesIcon /> <Trans>Assistant</Trans>
          </ToggleGroupItem>
        </ToggleGroup>
        {/* On a small screen the sheet around it has a button to close it, which takes this place. */}
        <div className="ml-auto flex max-lg:mr-9">
          {asking && <AssistantActions assistant={assistant} />}
          {!narrow && (
            <IconButton label={t`Close the pane`} onClick={() => setInspector(false)}>
              <PanelRightCloseIcon />
            </IconButton>
          )}
        </div>
      </div>
      <div className="min-h-0 flex-1">{asking ? assistantView : inspectorView}</div>
    </div>
  );
  const offline = ["pool_offline", "temporal_offline"].includes(errorCode(check.error));

  return (
    <>
      <HeaderActions>
        <Combobox
          mono={false}
          className="h-8 w-32 xl:w-44"
          value={flow}
          onChange={(value) => set({ flow: value || undefined, node: undefined })}
          options={[
            { value: "", label: t`All flows` },
            ...graph.flows.map((item) => ({ value: item.file, label: flows.flowName(item.file) })),
            ...(locked ? [] : [{ value: "+", label: t`New flow…` }]),
          ].filter((item) => item.value !== "+")}
          placeholder={t`All flows`}
        />
        <IconButton label={t`New flow`} blocked={locked} onClick={() => setNaming({ kind: "flow" })}>
          <PlusIcon />
        </IconButton>
        <button
          type="button"
          onClick={() => setDrawer(drawer === "problems" ? null : "problems")}
          className="hidden md:block"
        >
          {check.error ? (
            <StatusBadge tone="warning">{offline ? t`Checks are offline` : t`Not checked`}</StatusBadge>
          ) : !check.data && check.isFetching ? (
            <StatusBadge tone="neutral">
              <Trans>Checking…</Trans>
            </StatusBadge>
          ) : errors.length ? (
            <StatusBadge tone="destructive">
              {plural(errors.length, { one: "# problem", other: "# problems" })}
            </StatusBadge>
          ) : (
            <StatusBadge tone={problems.length ? "warning" : "success"}>
              {problems.length ? plural(problems.length, { one: "# warning", other: "# warnings" }) : t`Check passed`}
            </StatusBadge>
          )}
        </button>
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          value={search.yaml ? "yaml" : "graph"}
          onValueChange={(value) => value && set({ yaml: value === "yaml" })}
          className="hidden md:flex"
        >
          <ToggleGroupItem value="graph">
            <Trans>Graph</Trans>
          </ToggleGroupItem>
          <ToggleGroupItem value="yaml">YAML</ToggleGroupItem>
        </ToggleGroup>
        {!assistant.denied && (
          <IconButton
            label={inspector && asking ? t`Hide the assistant` : t`Assistant`}
            variant={inspector && asking ? "default" : "outline"}
            onClick={assist}
          >
            <SparklesIcon />
          </IconButton>
        )}
        {!isMain && (
          <ActionButton
            size="sm"
            variant="outline"
            blocked={locked}
            disabled={!dirty.length}
            onClick={() => setSaving(true)}
          >
            <SaveIcon /> <Trans>Save</Trans>
            {dirty.length > 0 && (
              <span className="size-2.5 rounded-full border-[1.5px] bg-warning" title={t`Unsaved changes`} />
            )}
          </ActionButton>
        )}
        {!isMain && (
          <Button size="sm" variant="outline" asChild className="hidden lg:inline-flex">
            <Link to="/projects/$project/changes" params={{ project }} search={{ env }}>
              <Trans>
                {/* A narrower header needs the space for the name of the flow. */}
                <GitMergeIcon className="hidden xl:block" /> Publish
              </Trans>
            </Link>
          </Button>
        )}
        <ActionButton
          size="sm"
          data-guide="build"
          blocked={allowed("run:read")}
          onClick={() => buildTargets(flow ? [flow] : [], flow ? t`The flow ${flows.flowName(flow)}` : undefined)}
        >
          <PlayIcon /> <Trans>Build</Trans>
        </ActionButton>
      </HeaderActions>

      <ResizablePanelGroup orientation="horizontal" className="h-full">
        <ResizablePanel id="main" minSize={320}>
          <ResizablePanelGroup orientation="vertical">
            <ResizablePanel id="canvas" minSize={160}>
              {search.yaml && !narrow ? (
                <ResizablePanelGroup orientation="horizontal">
                  <ResizablePanel id="graph" minSize={240}>
                    {canvasView}
                  </ResizablePanel>
                  <ResizableHandle />
                  <ResizablePanel id="yaml" minSize={240}>
                    {yamlView}
                  </ResizablePanel>
                </ResizablePanelGroup>
              ) : search.yaml ? (
                yamlView
              ) : (
                canvasView
              )}
            </ResizablePanel>
            {drawer && (
              <>
                <ResizableHandle />
                <ResizablePanel id="drawer" defaultSize={280} minSize={120} groupResizeBehavior="preserve-pixel-size">
                  <div className="flex h-full min-h-0 flex-col bg-card">
                    <div className="flex h-12 shrink-0 items-center gap-2 border-b px-4">
                      <ToggleGroup
                        type="single"
                        size="sm"
                        variant="outline"
                        value={drawer}
                        onValueChange={(value) => value && setDrawer(value as "preview" | "problems")}
                      >
                        <ToggleGroupItem value="preview">
                          <Trans>Preview</Trans>
                        </ToggleGroupItem>
                        <ToggleGroupItem value="problems">
                          <Trans>Problems</Trans>{" "}
                          {problems.length > 0 && (
                            <span className="text-xs text-muted-foreground">{problems.length}</span>
                          )}
                        </ToggleGroupItem>
                      </ToggleGroup>
                      {drawer === "preview" && node && (
                        <span className="font-mono text-xs text-muted-foreground">{node.name}</span>
                      )}
                      <div className="ml-auto flex">
                        <IconButton label={t`Close`} onClick={() => setDrawer(null)}>
                          <PanelBottomCloseIcon />
                        </IconButton>
                      </div>
                    </div>
                    {drawer === "problems" ? (
                      <ProblemList
                        problems={problems}
                        error={check.error}
                        onPick={(item) =>
                          item.node
                            ? select([item.node])
                            : item.file.startsWith("reports/")
                              ? void navigate({
                                  to: "/projects/$project/files",
                                  params: { project },
                                  search: { env, path: item.file, line: item.line },
                                })
                              : set({ flow: item.file.startsWith("flows/") ? item.file : undefined, yaml: true })
                        }
                      />
                    ) : node && previewable ? (
                      <PreviewPane key={node.name} request={{ node: node.name }} className="flex-1" />
                    ) : (
                      <p className="p-6 text-center text-sm text-muted-foreground">
                        {node?.kind === "model"
                          ? t`A model has no rows. Open its page to see its versions`
                          : node
                            ? t`A ${node.type} transform shows no rows. Select what it writes`
                            : t`Select a dataset to see its rows`}
                      </p>
                    )}
                  </div>
                </ResizablePanel>
              </>
            )}
          </ResizablePanelGroup>
        </ResizablePanel>
        {inspector && !narrow && (
          <>
            <ResizableHandle />
            <ResizablePanel
              id="inspector"
              defaultSize={420}
              minSize={320}
              maxSize="50%"
              groupResizeBehavior="preserve-pixel-size"
            >
              {sideView}
            </ResizablePanel>
          </>
        )}
      </ResizablePanelGroup>
      {narrow && (
        <Sheet open={inspector && (asking || node !== undefined)} onOpenChange={setInspector}>
          <SheetContent className="w-full p-0 sm:max-w-105">
            <SheetHeader className="sr-only">
              <SheetTitle>{asking ? t`Assistant` : t`Inspector`}</SheetTitle>
              <SheetDescription>
                {asking ? t`A chat about this flow` : t`The selected dataset or transform`}
              </SheetDescription>
            </SheetHeader>
            {sideView}
          </SheetContent>
        </Sheet>
      )}

      <DropdownMenu open={menu !== null} onOpenChange={(next) => !next && setMenu(null)}>
        <DropdownMenuTrigger asChild>
          <span className="fixed size-px" style={{ left: menu?.at.x ?? 0, top: menu?.at.y ?? 0 }} aria-hidden />
        </DropdownMenuTrigger>
        {menu?.group ? groupItems(menu.group) : menu?.place ? placeItems(menu) : menuItems}
      </DropdownMenu>
      <TableDialog typing={typing} taken={names} onClose={() => setTyping(null)} onSubmit={tableSave} />
      <ReplaceDialog
        replacing={replacing}
        graph={graph}
        flow={flow}
        known={known}
        onClose={() => setReplacing(null)}
        onSubmit={(edits) => {
          edit((before) => flows.editsApply(before, edits));
          toast.success(plural(edits.length, { one: "# place changed", other: "# places changed" }));
        }}
      />
      <BuildDialog request={build} onClose={() => setBuild(null)} />
      <SaveDialog open={saving} onOpenChange={setSaving} />
      <BranchCreate open={branching} onOpenChange={setBranching} />
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          deleting?.length === 1
            ? t`Delete ${deleting[0] ?? ""}?`
            : plural(deleting?.length ?? 0, { one: "Delete # node?", other: "Delete # nodes?" })
        }
        description={
          <>
            {removal(deleting ?? []).along.length > 0 && (
              <Trans>
                A transform and what it writes go together, so this also deletes{" "}
                <span className="font-mono text-foreground">{removal(deleting ?? []).along.join(", ")}</span>.
              </Trans>
            )}{" "}
            {removal(deleting ?? []).readers.length ? (
              <Trans>
                These transforms read what is deleted and will have an error:{" "}
                <span className="font-mono text-foreground">{removal(deleting ?? []).readers.join(", ")}</span>
              </Trans>
            ) : (
              t`Nothing else reads it. Undo brings it back.`
            )}
          </>
        }
        action={t`Delete`}
        destructive
        onConfirm={() => remove(deleting ?? [])}
      />
      <Confirm
        open={cutting !== null}
        onOpenChange={() => setCutting(null)}
        title={t`Disconnect ${cutting?.source ?? ""} from ${cutting?.target ?? ""}?`}
        description={t`${cutting?.target ?? ""} loses its input ${cutting?.port ?? ""}. A port that it needs stays on the canvas, empty.`}
        action={t`Disconnect`}
        onConfirm={() => cutting && edit((before) => flows.edgeDelete(before, cutting.target, cutting.port))}
      />
      <NameDialog
        open={naming?.kind === "rename"}
        onClose={() => setNaming(null)}
        title={t`Rename ${naming?.kind === "rename" ? naming.node : ""}`}
        initial={naming?.kind === "rename" ? naming.node : ""}
        taken={names}
        action={t`Rename`}
        effect={(name) => {
          if (naming?.kind !== "rename" || !name || name === naming.node) return null;
          const after = flows.nodeRename(files, naming.node, name);
          const touched = Object.keys(files).filter((file) => files[file] !== after[file]);
          return (
            <p className="text-sm text-muted-foreground">
              <Trans>Changes every place that names it in {touched.join(", ")}. What reads it is rebuilt.</Trans>
            </p>
          );
        }}
        onSubmit={(name) => {
          if (naming?.kind !== "rename") return;
          const from = naming.node;
          edit((before) => flows.nodeRename(before, from, name));
          set({ node: name });
        }}
      />
      <NameDialog
        free
        open={naming?.kind === "group"}
        onClose={() => setNaming(null)}
        title={t`Group the selection`}
        description={t`A group is a frame around datasets and transforms. It changes nothing in the data. For a group inside another one, name both, such as sales/cleaning.`}
        initial={textOf(node?.value.group)}
        taken={[]}
        action={t({ message: "Group", context: "verb" })}
        onSubmit={(name) =>
          naming?.kind === "group" &&
          edit((before) => flows.nodesGroup(before, naming.nodes, flows.groupPath(name) || undefined))
        }
      />
      <NameDialog
        free
        open={naming?.kind === "regroup"}
        onClose={() => setNaming(null)}
        title={t`Rename or move ${naming?.kind === "regroup" ? naming.group : ""}`}
        description={t`To move the group into another one, name both, such as sales/cleaning. What is in the group goes along.`}
        initial={naming?.kind === "regroup" ? naming.group : ""}
        taken={[]}
        action={t`Save`}
        effect={(name) =>
          naming?.kind === "regroup" &&
          flows.groupPath(name) !== naming.group &&
          groups.includes(flows.groupPath(name)) && (
            <p className="text-sm text-muted-foreground">
              <Trans>There is a group {flows.groupPath(name)} already. The two become one.</Trans>
            </p>
          )
        }
        onSubmit={(name) => naming?.kind === "regroup" && regroup(naming.group, flows.groupPath(name))}
      />
      <NameDialog
        open={naming?.kind === "move" || naming?.kind === "flow"}
        onClose={() => setNaming(null)}
        title={naming?.kind === "move" ? t`Move to a new flow` : t`New flow`}
        description={
          naming?.kind === "move"
            ? t`Everything keeps working, because names are unique in the project.`
            : t`A flow is one YAML file and one page of the canvas.`
        }
        taken={graph.flows.map((item) => flows.flowName(item.file))}
        action={naming?.kind === "move" ? t`Move` : t`Create`}
        onSubmit={(name) => {
          const file = `flows/${name}.yaml`;
          if (naming?.kind === "move") edit((before) => flows.nodesMove(before, naming.nodes, file));
          else edit((before) => ({ ...before, [file]: flows.EMPTY_FLOW }));
          set({ flow: file, node: undefined });
        }}
      />
    </>
  );
}

type Problem = {
  severity: "error" | "warning";
  message: string;
  file: string;
  line: number;
  node: string | null;
  field: string;
};

function ProblemList({
  problems,
  error,
  onPick,
}: {
  problems: Problem[];
  error: unknown;
  onPick: (item: Problem) => void;
}) {
  if (error)
    return (
      <p className="p-4 text-sm text-warning-ink">
        <Trans>{errorText(error)}. Editing and building still work.</Trans>
      </p>
    );
  if (!problems.length)
    return (
      <p className="p-6 text-center text-sm text-muted-foreground">
        <Trans>No problems. Every schema could be derived.</Trans>
      </p>
    );
  return (
    <ul className="overflow-auto">
      {problems.map((item, index) => (
        <li key={index}>
          <button
            type="button"
            className="flex w-full items-start gap-3 border-b px-4 py-2 text-left text-sm hover:bg-accent"
            onClick={() => onPick(item)}
          >
            <TriangleAlertIcon
              className={
                item.severity === "error"
                  ? "mt-0.5 size-4 shrink-0 text-destructive-ink"
                  : "mt-0.5 size-4 shrink-0 text-warning-ink"
              }
            />
            <span className="min-w-0 flex-1">
              {item.node && <span className="mr-2 font-mono text-[0.8125rem] font-bold">{item.node}</span>}
              {item.message}
            </span>
            <span className="shrink-0 font-mono text-xs text-muted-foreground">
              {item.file}:{item.line}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** A new flow offers an upload and a first dataset. */
function EmptyFlow({
  locked,
  onAdd,
  onBranch,
  onType,
  onUpload,
  onDescribe,
}: {
  locked: string | undefined;
  onAdd: () => void;
  onType: () => void;
  onBranch: () => void;
  onUpload: (file: File) => void;
  onDescribe: (() => void) | undefined;
}) {
  const field = useRef<HTMLInputElement>(null);
  return (
    <EmptyState
      icon={WorkflowIcon}
      title={t`Start with some data`}
      className="h-full"
      action={
        locked ? (
          <Button size="sm" onClick={onBranch}>
            <Trans>Create a branch to edit</Trans>
          </Button>
        ) : (
          <div className="flex flex-wrap justify-center gap-2">
            <Button size="sm" onClick={() => field.current?.click()}>
              <UploadIcon /> <Trans>Upload a file</Trans>
            </Button>
            <Button size="sm" variant="outline" onClick={onAdd}>
              <DatabaseIcon /> <Trans>Read from a connection</Trans>
            </Button>
            <Button size="sm" variant="outline" onClick={onType}>
              <KeyboardIcon /> <Trans>Type a small table</Trans>
            </Button>
            {onDescribe && (
              <Button size="sm" variant="outline" onClick={onDescribe}>
                <SparklesIcon /> <Trans>Describe what to build</Trans>
              </Button>
            )}
            <input
              ref={field}
              type="file"
              hidden
              onChange={(event) => event.target.files?.[0] && onUpload(event.target.files[0])}
            />
          </div>
        )
      }
    >
      {locked
        ? t`main holds what runs in production. Edit on a branch, which has its own data.`
        : t`Drop a Parquet, CSV or Excel file here, or read from a connection. Every transform after it shows its rows at once.`}
    </EmptyState>
  );
}
