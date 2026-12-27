import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@datenstrecke/ui/components/resizable";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import {
  BoxSelectIcon,
  CopyIcon,
  DatabaseIcon,
  ExternalLinkIcon,
  FileTextIcon,
  FolderInputIcon,
  LockIcon,
  type LucideIcon,
  MoreHorizontalIcon,
  PanelBottomIcon,
  PencilIcon,
  PlayIcon,
  PlusIcon,
  SaveIcon,
  SquarePenIcon,
  Table2Icon,
  Trash2Icon,
  TriangleAlertIcon,
  UploadIcon,
  WorkflowIcon,
} from "lucide-react";
import { type DragEvent, Suspense, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import * as flows from "@/entities/flow";
import { RunBadge } from "@/entities/run";
import { BranchCreate } from "@/features/branch-switch";
import { BuildDialog, type BuildRequest } from "@/features/build-start";
import { errorCode, errorText, uploadCreateMutation, uploadListQueryKey } from "@/shared/api";
import { ActionButton, Combobox, Confirm, EmptyState, ErrorState, IconButton, Page, StatusBadge } from "@/shared/kit";
import { type Command, useCommands } from "@/shared/lib/commands";
import { ago, plural } from "@/shared/lib/format";
import { useMedia } from "@/shared/lib/media";
import { useStored } from "@/shared/lib/storage";
import { HeaderActions } from "@/widgets/app-shell";
import { CodeEditor } from "@/widgets/code-editor";
import { PreviewPane } from "@/widgets/data-table";
import { FlowCanvas, type FlowCanvasHandle } from "@/widgets/flow-canvas";

import type { Addition } from "../model/additions";
import { cardsBuild, type Color, COLORS, statusOf } from "../model/cards";
import { useBranchChanges, useLiveRun, useNodeStates, useOpenDocument } from "../model/data";
import { useFlowSearch } from "../model/search";
import { AddPicker } from "./AddPicker";
import { Inspector } from "./Inspector";
import { NameDialog } from "./NameDialog";
import { SaveDialog } from "./SaveDialog";
import { Toolbar } from "./Toolbar";
import { textOf } from "@/shared/lib/text";

type Point = { x: number; y: number };
type Wire = { source: string; target: string; port: string };
/** What is about to be added: a transform after a dataset, or before the input that a wire leads to. */
type Pending = { from?: string; edge?: Wire; at?: Point };
type Naming =
  | { kind: "rename"; node: string }
  | { kind: "group"; nodes: string[] }
  | { kind: "move"; nodes: string[] }
  | { kind: "flow" };

/** The transforms whose rows show without a build. */
const LAZY = ["query", "sql", "python", "split", "predict", "sync"];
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
  return document.ready ? <Editor /> : <Skeleton className="m-4 h-[calc(100%-2rem)]" aria-label="Loading the flow" />;
}

function Editor() {
  const { project, env, branch, isMain, allowed, locked, path } = useEnvironment();
  const { search, set } = useFlowSearch();
  const { base, files, past, future, edit, undo, redo } = flows.useFlowDocument();
  const navigate = useNavigate();
  const client = useQueryClient();
  const narrow = useMedia("(max-width: 1023px)");
  const canvas = useRef<FlowCanvasHandle>(null);
  const searchField = useRef<HTMLInputElement>(null);

  const graph = flows.useFlowGraph();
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
  const [vertical, setVertical] = useStored("flow-direction-down", false);
  const [inspector, setInspector] = useStored("inspector", true);
  const [drawer, setDrawer] = useState<"preview" | "problems" | null>(null);
  const [saving, setSaving] = useState(false);
  const [branching, setBranching] = useState(false);
  const [build, setBuild] = useState<BuildRequest | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [menu, setMenu] = useState<Point | null>(null);
  const [deleting, setDeleting] = useState<string[] | null>(null);
  const [cutting, setCutting] = useState<Wire | null>(null);
  const [naming, setNaming] = useState<Naming | null>(null);

  const { cards, edges, legend } = useMemo(
    () =>
      cardsBuild({
        graph,
        flow,
        check: check.data,
        states,
        run,
        color,
        filter: search.q ?? "",
        selected,
        collapsed,
        changes,
      }),
    [graph, flow, check.data, states, run, color, search.q, selected, collapsed, changes],
  );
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

  const select = (ids: string[]) => {
    const boxes = ids.find((id) => id.startsWith("box:"));
    if (boxes) return setCollapsed(collapsed.filter((group) => group !== boxes.slice(4)));
    const stub =
      ids.length === 1 && flow && graph.byName[ids[0] ?? ""]?.file !== flow ? graph.byName[ids[0] ?? ""] : undefined;
    setExtra(ids.slice(1));
    return set({ node: ids[0], ...(stub ? { flow: stub.file } : {}) });
  };
  const open = (name: string) => {
    const target = graph.byName[name];
    const own = target?.type === "python" && target.value.code !== undefined;
    if (target?.role === "transform" && (target.type === "query" || target.type === "sql" || own)) {
      return void navigate({ to: "/projects/$project/edit/$node", params: { project, node: name }, search: { env } });
    }
    if (target?.role === "transform" && (target.type === "python" || target.type === "train_python")) {
      const file = `${textOf(target.value.function).split(":")[0]?.replaceAll(".", "/")}.py`;
      return void navigate({ to: "/projects/$project/files", params: { project }, search: { env, path: file } });
    }
    return setInspector(true);
  };
  /** The dataset that a new transform reads first: the selected one, or what the selected transform writes. */
  const last = node?.role === "dataset" ? node : graph.byName[node?.outputs.find((slot) => slot.data)?.data ?? ""];
  const next = last && flows.isReadable(last) ? last : undefined;
  const reading = selected.length === 1 ? next : undefined;
  const add = (choice: Addition, given?: Pending) => {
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
    setInspector(true);
  };
  const copy = () => {
    void navigator.clipboard.writeText(flows.nodesCopy(files, selected));
    toast.success(`${plural(selected.length, "node")} copied as YAML`);
  };
  const paste = async (text?: string) => {
    const pasted = flows.nodesPaste(files, writeTo, text ?? (await navigator.clipboard.readText()));
    if (!pasted.names.length) return toast.error("The clipboard holds no datasets or transforms");
    edit(() => pasted.files);
    setExtra(pasted.names.slice(1));
    return set({ node: pasted.names[0] });
  };
  const remove = (gone: string[]) => {
    edit((before) => flows.nodesDelete(before, gone));
    setExtra([]);
    set({ node: undefined });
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
      toast.success(`${name} is uploaded and added as a dataset`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const drop = (event: DragEvent) => {
    event.preventDefault();
    if (locked) return toast.error(locked);
    const accepted = [...event.dataTransfer.files].filter((file) => DATA_FILE.test(file.name));
    if (!accepted.length) return toast.error("Drop a data file, such as Parquet, CSV or Excel");
    for (const file of accepted) upload.mutate({ path, body: { file } });
    return undefined;
  };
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

  const none = selected.length ? undefined : "Select a dataset or a transform first";
  const buildTargets = (targets: string[], title?: string) => setBuild({ targets, ...(title ? { title } : {}) });
  const canvasCommand = (command: Omit<Command, "where">): Command => ({ ...command, where: "canvas" });
  useCommands([
    {
      id: "flow:save",
      title: "Save",
      group: "Flow",
      shortcut: "mod+s",
      run: () => setSaving(true),
      disabled: locked ?? (dirty.length ? undefined : "Nothing to save"),
    },
    {
      id: "flow:undo",
      title: "Undo",
      group: "Flow",
      shortcut: "mod+z",
      run: undo,
      disabled: past.length ? undefined : "Nothing to undo",
    },
    {
      id: "flow:redo",
      title: "Redo",
      group: "Flow",
      shortcut: "mod+shift+z",
      run: redo,
      disabled: future.length ? undefined : "Nothing to redo",
    },
    {
      id: "flow:build",
      title: "Build everything that is stale",
      group: "Flow",
      run: () => buildTargets([]),
      disabled: allowed("run:read"),
    },
    { id: "flow:new", title: "New flow", group: "Flow", run: () => setNaming({ kind: "flow" }), disabled: locked },
    { id: "add:dataset", title: "Add a dataset", group: "Flow", run: () => add("dataset"), disabled: locked },
    ...flows.TRANSFORM_TYPES.map((type) => ({
      id: `add:${type}`,
      title: `Add a ${type} transform`,
      group: "Flow",
      run: () => add(type),
      disabled: locked,
    })),
    canvasCommand({
      id: "flow:add",
      title: "Add a transform after the selection",
      group: "Flow",
      shortcut: "a",
      run: () => canvas.current && setPending(next ? { from: next.name } : {}),
      disabled: locked ?? (graph.nodes.length ? undefined : "Start with a dataset"),
    }),
    canvasCommand({
      id: "node:preview",
      title: "Preview the selection",
      group: "Selection",
      shortcut: "p",
      run: () => setDrawer(drawer === "preview" ? null : "preview"),
      disabled: none,
    }),
    canvasCommand({
      id: "node:build",
      title: "Build the selection",
      group: "Selection",
      shortcut: "b",
      run: () => buildTargets(selected),
      disabled: none ?? allowed("run:read"),
    }),
    canvasCommand({
      id: "node:open",
      title: "Open the full editor",
      group: "Selection",
      shortcut: "enter",
      run: () => node && open(node.name),
      disabled: none,
    }),
    {
      id: "node:duplicate",
      title: "Duplicate",
      group: "Selection",
      shortcut: "mod+d",
      run: () => void paste(flows.nodesCopy(files, selected)),
      disabled: locked ?? none,
    },
    { id: "node:copy", title: "Copy as YAML", group: "Selection", run: copy, disabled: none },
    { id: "node:paste", title: "Paste", group: "Flow", run: () => void paste(), disabled: locked },
    {
      id: "node:rename",
      title: "Rename",
      group: "Selection",
      run: () => node && setNaming({ kind: "rename", node: node.name }),
      disabled: locked ?? none,
    },
    {
      id: "node:group",
      title: "Group the selection",
      group: "Selection",
      shortcut: "mod+g",
      run: () => setNaming({ kind: "group", nodes: selected }),
      disabled: locked ?? none,
    },
    canvasCommand({
      id: "node:delete",
      title: "Delete",
      group: "Selection",
      shortcut: "delete",
      run: () => setDeleting(selected),
      disabled: locked ?? none,
    }),
    canvasCommand({
      id: "view:search",
      title: "Search on the canvas",
      group: "View",
      shortcut: "/",
      run: () => searchField.current?.focus(),
    }),
    canvasCommand({
      id: "view:fit",
      title: "Fit the graph",
      group: "View",
      shortcut: "f",
      run: () => canvas.current?.fit(),
    }),
    canvasCommand({
      id: "view:fit-selection",
      title: "Fit the selection",
      group: "View",
      shortcut: "shift+f",
      run: () => canvas.current?.fit(selected),
      disabled: none,
    }),
    canvasCommand({
      id: "view:yaml",
      title: "Show or hide the YAML",
      group: "View",
      shortcut: "y",
      run: () => set({ yaml: !search.yaml }),
    }),
    canvasCommand({
      id: "view:clear",
      title: "Clear the selection",
      group: "View",
      shortcut: "escape",
      run: () => select([]),
    }),
    ...(["left", "right", "up", "down"] as const).map((key) =>
      canvasCommand({
        id: `move:${key}`,
        title: {
          left: "Select what it comes from",
          right: "Select what comes from it",
          up: "Select the node above",
          down: "Select the node below",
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
  const previewable = node && (node.role === "dataset" ? node.kind !== "model" : LAZY.includes(node.type));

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
    <DropdownMenuContent align="start" className="w-56">
      {entry(Table2Icon, "Preview", () => setDrawer("preview"), { keys: "P", blocked: allowed("dataset:preview") })}
      {entry(PlayIcon, "Build", () => buildTargets(selected), { keys: "B", blocked: allowed("run:read") })}
      {node?.role === "transform" &&
        ["query", "sql", "python", "train_python"].includes(node.type) &&
        entry(SquarePenIcon, "Open the full editor", () => open(node.name), { keys: "↵" })}
      {node?.role === "dataset" && (
        <DropdownMenuItem asChild>
          <Link to={page} params={{ project, node: node.name }} search={{ env }}>
            <ExternalLinkIcon /> {node.kind === "model" ? "Open the model" : "Open the data"}
          </Link>
        </DropdownMenuItem>
      )}
      <DropdownMenuSeparator />
      {selected.length === 1 &&
        node &&
        entry(PencilIcon, "Rename", () => setNaming({ kind: "rename", node: node.name }), { blocked: locked })}
      {entry(CopyIcon, "Duplicate", () => void paste(flows.nodesCopy(files, selected)), {
        keys: "⌘D",
        blocked: locked,
      })}
      {entry(FileTextIcon, "Copy as YAML", copy)}
      {entry(BoxSelectIcon, "Group", () => setNaming({ kind: "group", nodes: selected }), {
        keys: "⌘G",
        blocked: locked,
      })}
      {selected.some((name) => graph.byName[name]?.value.group) &&
        entry(BoxSelectIcon, "Ungroup", () => edit((before) => flows.nodesGroup(before, selected, undefined)), {
          blocked: locked,
        })}
      {entry(FolderInputIcon, "Move to a new flow", () => setNaming({ kind: "move", nodes: selected }), {
        blocked: locked,
      })}
      <DropdownMenuSeparator />
      {entry(Trash2Icon, "Delete", () => setDeleting(selected), { keys: "⌫", blocked: locked, danger: true })}
    </DropdownMenuContent>
  );
  const nodeMenu = (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Actions">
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
          onUpload={(file) => upload.mutate({ path, body: { file } })}
        />
      ) : (
        <FlowCanvas
          ref={canvas}
          graphId={`${project}@${branch}|${flow}|${collapsed.join()}`}
          positionsKey={`positions:${project}|${flow}`}
          cards={cards}
          edges={edges}
          selected={selected}
          direction={vertical ? "DOWN" : "RIGHT"}
          editable={!locked && !broken}
          onSelect={select}
          onOpen={open}
          onMenu={(id, at) => {
            if (!graph.byName[id]) return;
            if (!selected.includes(id)) select([id]);
            setMenu(at);
          }}
          onGroupToggle={(group) => setCollapsed([...collapsed, group])}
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
                  Syntax error on line {broken[1].line}. This is the last valid state
                </span>
              </button>
            ) : (
              locked && (
                <div className="flex items-center gap-3 rounded-lg border bg-popover px-3 py-1.5 text-sm shadow-xs">
                  <LockIcon className="size-4 text-muted-foreground" />
                  <span>{isMain ? "main is read-only" : locked}</span>
                  {!allowed("flow:write") && (
                    <Button size="xs" variant="secondary" onClick={() => setBranching(true)}>
                      Edit on a branch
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
                  title={`Started ${ago(newest.created_at)}`}
                >
                  <RunBadge status={newest.status} />
                </Link>
              )}
              {stale > 0 && <StatusBadge tone="warning">{stale} stale</StatusBadge>}
            </div>
          }
          toolbar={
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
              <Toolbar
                locked={locked}
                source={reading}
                canUndo={past.length > 0}
                canRedo={future.length > 0}
                color={color}
                vertical={vertical}
                filter={search.q ?? ""}
                searchRef={searchField}
                onAdd={(type) => add(type)}
                onUndo={undo}
                onRedo={redo}
                onTidy={() => canvas.current?.tidy()}
                onColor={(next) => set({ color: next === "status" ? undefined : next })}
                onDirection={() => setVertical(!vertical)}
                onFilter={(text) => set({ q: text || undefined })}
              />
            </div>
          }
        />
      )}
    </div>
  );
  const yamlFile = flow || node?.file || graph.flows[0]?.file;
  const yamlView = yamlFile && (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-12 shrink-0 items-center border-b bg-card px-4 font-mono text-[13px]">{yamlFile}</div>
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
      locked={locked ?? (node && graph.broken[node.file] ? `Fix the syntax error in ${node.file} first` : undefined)}
      tab={search.tab}
      onTab={(tab) => set({ tab })}
      onClose={() => setInspector(false)}
      onRename={() => node && setNaming({ kind: "rename", node: node.name })}
      menu={nodeMenu}
    />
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
            { value: "", label: "All flows" },
            ...graph.flows.map((item) => ({ value: item.file, label: flows.flowName(item.file) })),
            ...(locked ? [] : [{ value: "+", label: "New flow…" }]),
          ].filter((item) => item.value !== "+")}
          placeholder="All flows"
        />
        <IconButton label="New flow" blocked={locked} onClick={() => setNaming({ kind: "flow" })}>
          <PlusIcon />
        </IconButton>
        <button
          type="button"
          onClick={() => setDrawer(drawer === "problems" ? null : "problems")}
          className="hidden md:block"
        >
          {check.error ? (
            <StatusBadge tone="warning">{offline ? "Checks are offline" : "Not checked"}</StatusBadge>
          ) : !check.data && check.isFetching ? (
            <StatusBadge tone="neutral">Checking…</StatusBadge>
          ) : errors.length ? (
            <StatusBadge tone="destructive">{plural(errors.length, "problem")}</StatusBadge>
          ) : (
            <StatusBadge tone={problems.length ? "warning" : "success"}>
              {problems.length ? plural(problems.length, "warning") : "Check passed"}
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
          <ToggleGroupItem value="graph">Graph</ToggleGroupItem>
          <ToggleGroupItem value="yaml">YAML</ToggleGroupItem>
        </ToggleGroup>
        {!isMain && (
          <ActionButton
            size="sm"
            variant="outline"
            blocked={locked}
            disabled={!dirty.length}
            onClick={() => setSaving(true)}
          >
            <SaveIcon /> Save
            {dirty.length > 0 && (
              <span className="size-2.5 rounded-full border-[1.5px] bg-warning" title="Unsaved changes" />
            )}
          </ActionButton>
        )}
        {!isMain && (
          <Button size="sm" variant="outline" asChild className="hidden lg:inline-flex">
            <Link to="/projects/$project/changes" params={{ project }} search={{ env }}>
              Publish
            </Link>
          </Button>
        )}
        <ActionButton
          size="sm"
          blocked={allowed("run:read")}
          onClick={() => buildTargets(flow ? [flow] : [], flow ? `The flow ${flows.flowName(flow)}` : undefined)}
        >
          <PlayIcon /> Build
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
                        value={drawer}
                        onValueChange={(value) => value && setDrawer(value as "preview" | "problems")}
                      >
                        <ToggleGroupItem value="preview">Preview</ToggleGroupItem>
                        <ToggleGroupItem value="problems">
                          Problems{" "}
                          {problems.length > 0 && (
                            <span className="text-xs text-muted-foreground">{problems.length}</span>
                          )}
                        </ToggleGroupItem>
                      </ToggleGroup>
                      {drawer === "preview" && node && (
                        <span className="font-mono text-xs text-muted-foreground">{node.name}</span>
                      )}
                      <div className="ml-auto flex">
                        <IconButton label="Close" onClick={() => setDrawer(null)}>
                          <PanelBottomIcon />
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
                            : set({ flow: item.file.startsWith("flows/") ? item.file : undefined, yaml: true })
                        }
                      />
                    ) : node && previewable ? (
                      <PreviewPane key={node.name} request={{ node: node.name }} className="flex-1" />
                    ) : (
                      <p className="p-6 text-center text-sm text-muted-foreground">
                        {node?.kind === "model"
                          ? "A model has no rows. Open its page to see its versions"
                          : node
                            ? `A ${node.type} transform shows no rows. Select what it writes`
                            : "Select a dataset to see its rows"}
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
              {inspectorView}
            </ResizablePanel>
          </>
        )}
      </ResizablePanelGroup>
      {narrow && (
        <Sheet open={inspector && node !== undefined} onOpenChange={setInspector}>
          <SheetContent className="w-full p-0 sm:max-w-105">
            <SheetHeader className="sr-only">
              <SheetTitle>Inspector</SheetTitle>
              <SheetDescription>The selected dataset or transform</SheetDescription>
            </SheetHeader>
            {inspectorView}
          </SheetContent>
        </Sheet>
      )}

      <DropdownMenu open={menu !== null} onOpenChange={(next) => !next && setMenu(null)}>
        <DropdownMenuTrigger asChild>
          <span className="fixed size-px" style={{ left: menu?.x ?? 0, top: menu?.y ?? 0 }} aria-hidden />
        </DropdownMenuTrigger>
        {menuItems}
      </DropdownMenu>
      <BuildDialog request={build} onClose={() => setBuild(null)} />
      <SaveDialog open={saving} onOpenChange={setSaving} />
      <BranchCreate open={branching} onOpenChange={setBranching} />
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={`Delete ${deleting?.length === 1 ? deleting[0] : plural(deleting?.length ?? 0, "node")}?`}
        description={
          <>
            {removal(deleting ?? []).along.length > 0 && (
              <>
                A transform and what it writes go together, so this also deletes{" "}
                <span className="font-mono text-foreground">{removal(deleting ?? []).along.join(", ")}</span>.{" "}
              </>
            )}
            {removal(deleting ?? []).readers.length ? (
              <>
                These transforms read what is deleted and will have an error:{" "}
                <span className="font-mono text-foreground">{removal(deleting ?? []).readers.join(", ")}</span>
              </>
            ) : (
              "Nothing else reads it. Undo brings it back."
            )}
          </>
        }
        action="Delete"
        destructive
        onConfirm={() => remove(deleting ?? [])}
      />
      <Confirm
        open={cutting !== null}
        onOpenChange={() => setCutting(null)}
        title={`Disconnect ${cutting?.source ?? ""} from ${cutting?.target ?? ""}?`}
        description={`${cutting?.target ?? "The transform"} loses its input ${cutting?.port ?? ""}. A port that it needs stays on the canvas, empty.`}
        action="Disconnect"
        onConfirm={() => cutting && edit((before) => flows.edgeDelete(before, cutting.target, cutting.port))}
      />
      <NameDialog
        open={naming?.kind === "rename"}
        onClose={() => setNaming(null)}
        title={`Rename ${naming?.kind === "rename" ? naming.node : ""}`}
        initial={naming?.kind === "rename" ? naming.node : ""}
        taken={names}
        action="Rename"
        effect={(name) => {
          if (naming?.kind !== "rename" || !name || name === naming.node) return null;
          const after = flows.nodeRename(files, naming.node, name);
          const touched = Object.keys(files).filter((file) => files[file] !== after[file]);
          return (
            <p className="text-sm text-muted-foreground">
              Changes every place that names it in {touched.join(", ")}. What reads it is rebuilt.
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
        title="Group the selection"
        description="A group is a frame around datasets and transforms. It changes nothing in the data."
        initial={textOf(node?.value.group)}
        taken={[]}
        action="Group"
        onSubmit={(name) => naming?.kind === "group" && edit((before) => flows.nodesGroup(before, naming.nodes, name))}
      />
      <NameDialog
        open={naming?.kind === "move" || naming?.kind === "flow"}
        onClose={() => setNaming(null)}
        title={naming?.kind === "move" ? "Move to a new flow" : "New flow"}
        description={
          naming?.kind === "move"
            ? "Everything keeps working, because names are unique in the project."
            : "A flow is one YAML file and one page of the canvas."
        }
        taken={graph.flows.map((item) => flows.flowName(item.file))}
        action={naming?.kind === "move" ? "Move" : "Create"}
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
    return <p className="p-4 text-sm text-warning-ink">{errorText(error)}. Editing and building still work.</p>;
  if (!problems.length)
    return <p className="p-6 text-center text-sm text-muted-foreground">No problems. Every schema could be derived.</p>;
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
              {item.node && <span className="mr-2 font-mono text-[13px] font-bold">{item.node}</span>}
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
  onUpload,
}: {
  locked: string | undefined;
  onAdd: () => void;
  onBranch: () => void;
  onUpload: (file: File) => void;
}) {
  const field = useRef<HTMLInputElement>(null);
  return (
    <EmptyState
      icon={WorkflowIcon}
      title="Start with some data"
      className="h-full"
      action={
        locked ? (
          <Button size="sm" onClick={onBranch}>
            Create a branch to edit
          </Button>
        ) : (
          <div className="flex gap-2">
            <Button size="sm" onClick={() => field.current?.click()}>
              <UploadIcon /> Upload a file
            </Button>
            <Button size="sm" variant="outline" onClick={onAdd}>
              <DatabaseIcon /> Read from a connection
            </Button>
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
        ? "main holds what runs in production. Edit on a branch, which has its own data."
        : "Drop a Parquet, CSV or Excel file here, or read from a connection. Every transform after it shows its rows at once."}
    </EmptyState>
  );
}
