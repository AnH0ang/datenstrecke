import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { ArrowDownIcon, ArrowUpIcon, CheckIcon, LockIcon, PlusIcon, Trash2Icon, WorkflowIcon } from "lucide-react";
import { type ReactNode, Suspense, useEffect, useMemo, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  DATA,
  edgeAdd,
  type FlowNode,
  graphDerive,
  nameFree,
  nodeSet,
  useCheck,
  useFlowDocument,
  useOverrides,
  type Value,
} from "@/entities/flow";
import { BuildButton } from "@/features/build-start";
import { codeGet, errorText, flowFileListOptions } from "@/shared/api";
import { EmptyState, IconButton, Page, StatusBadge } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/shared/ui/command";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/shared/ui/resizable";
import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";
import { HeaderActions } from "@/widgets/app-shell";
import { CodeEditor } from "@/widgets/code-editor";
import { PreviewPane } from "@/widgets/data-table";
import {
  type ColumnInfo,
  OpForm,
  opKey,
  OPS,
  opSummary,
  opTitle,
  useColumnsOf,
  useVariables,
} from "@/widgets/node-form";
import { textOf } from "@/shared/lib/text";

/** The full editor of a query or sql transform. It keeps the header, so one step back returns to the same one. */
export function NodeEditorPage() {
  const { node: name = "" } = useParams({ strict: false }) as { node?: string };
  const { project, env, branch, path, locked } = useEnvironment();
  const { key, files, open } = useFlowDocument();
  const wanted = `${project}@${branch}`;
  const { data } = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), enabled: key !== wanted });
  useEffect(() => {
    if (data && useFlowDocument.getState().key !== wanted) open(wanted, data.commit, data.files);
  }, [data, wanted, open]);
  const node = useMemo(() => graphDerive(files).byName[name], [files, name]);
  if (key !== wanted) return <Skeleton className="m-4 h-96" />;
  const back = { to: "/projects/$project", params: { project }, search: { env, node: name } } as const;
  if (!node || node.role !== "transform" || (node.type !== "query" && node.type !== "sql")) {
    return (
      <Page>
        <EmptyState
          icon={WorkflowIcon}
          title={node ? `${name} has no full editor` : `No transform ${name} on ${branch}`}
          action={
            <Button asChild variant="outline">
              <Link {...back}>Back to the flow</Link>
            </Button>
          }
        />
      </Page>
    );
  }
  return (
    <>
      <HeaderActions>
        {locked && (
          <StatusBadge tone="neutral">
            <LockIcon className="size-3" /> Read-only
          </StatusBadge>
        )}
        <BuildButton targets={[name]} size="sm" variant="outline" />
        <Button size="sm" asChild>
          <Link {...back}>
            <CheckIcon /> Done
          </Link>
        </Button>
      </HeaderActions>
      {node.type === "query" ? <QueryBuilder node={node} locked={locked} /> : <SqlEditor node={node} locked={locked} />}
    </>
  );
}

const asColumns = (schema: Record<string, string> | undefined): ColumnInfo[] =>
  Object.entries(schema ?? {}).map(([name, type]) => ({ name, type }));

/** The ops that fit the type of a column. Each choice adds one step after the selected one. */
function columnSteps(column: string, type: string): { title: string; op: Value }[] {
  const number = /^(U?Int|Float|Decimal)/.test(type);
  const quoted = /^[a-z_][a-z0-9_]*$/i.test(column) ? column : `"${column}"`;
  return [
    { title: "Filter rows", op: { filter: number ? `${quoted} > 0` : type === "Boolean" ? quoted : `${quoted} = ''` } },
    { title: "Compute from it", op: { with_columns: { [`${column}_new`]: quoted } } },
    { title: "Rename", op: { rename: { [column]: `${column}_new` } } },
    { title: "Change the type", op: { cast: { [column]: number ? "String" : "Int64" } } },
    { title: "Fill nulls", op: { fill_null: { columns: [column], value: number ? 0 : "unknown" } } },
    { title: "Sort descending", op: { sort: [`${column} DESC NULLS LAST`] } },
    { title: "Group by it", op: { group_by: { by: [column], agg: { rows: "COUNT(*)" } } } },
    { title: "Drop", op: { drop: [column] } },
  ];
}

function QueryBuilder({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { step } = useSearch({ strict: false }) as { step?: number };
  const navigate = useNavigate();
  const edit = useFlowDocument((state) => state.edit);
  const check = useCheck();
  const variables = useVariables();
  const columnsOf = useColumnsOf();
  const [side, setSide] = useState<"before" | "after">("after");
  const [adding, setAdding] = useState(false);
  const ops = useMemo(() => (Array.isArray(node.value.ops) ? (node.value.ops as Value[]) : []), [node]);
  const ports = useMemo(() => Object.fromEntries(node.inputs.map((slot) => [slot.port, slot.data])), [node]);
  const written = node.outputs.flatMap((slot) => (slot.data ? [slot.data] : []));
  /** A join reads an input by its port, so a dataset that it wants becomes an input first. */
  const wire = (data: string) => {
    edit((files) => edgeAdd(files, data, node.name, "+"));
    return nameFree(data, Object.keys(ports));
  };
  // -1 stands for the input, before any step.
  const at = Math.min(step ?? ops.length - 1, ops.length - 1);
  const go = (index: number) =>
    void navigate({ to: ".", search: ((before: object) => ({ ...before, step: index })) as never, replace: true });
  const save = (next: Value[], tag?: string) => edit((files) => nodeSet(files, node.name, ["ops"], next), tag);

  const schemas = check.data?.ops[node.name] ?? [];
  const before = schemas[at] ? asColumns(schemas[at]) : at <= 0 ? columnsOf(ports[DATA]) : [];
  const after = asColumns(schemas[at + 1]);
  const errors = (check.data?.diagnostics ?? []).filter((item) => item.node === node.name);
  const errorsOf = (index: number) =>
    errors
      .filter((item) => item.field === `ops.${index}` || item.field.startsWith(`ops.${index}.`))
      .map((item) => ({ ...item, field: item.field.replace(new RegExp(`^ops\\.${index}\\.?`), "") }));
  const added = new Set(
    after.filter((column) => !before.some((item) => item.name === column.name)).map((column) => column.name),
  );
  const op = ops[at];

  const insert = (value: Value) => {
    const next = [...ops.slice(0, at + 1), value, ...ops.slice(at + 1)];
    save(next);
    go(at + 1);
  };
  const swap = (from: number, to: number) => {
    const next = [...ops];
    [next[from], next[to]] = [next[to] as Value, next[from] as Value];
    save(next);
    go(to);
  };
  const remove = (index: number) => {
    save(ops.filter((_, other) => other !== index));
    go(Math.max(index - 1, -1));
  };
  const header = (column: string, type: string, content: ReactNode) =>
    locked ? (
      content
    ) : (
      <div className="flex items-center gap-1">
        <div className="min-w-0 flex-1">{content}</div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-xs" aria-label={`Steps for ${column}`}>
              <PlusIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {columnSteps(column, type).map((item) => (
              <DropdownMenuItem key={item.title} onSelect={() => insert(item.op)}>
                {item.title}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    );

  return (
    <ResizablePanelGroup orientation="horizontal" className="h-full">
      <ResizablePanel
        id="steps"
        defaultSize={320}
        minSize={240}
        maxSize="40%"
        groupResizeBehavior="preserve-pixel-size"
      >
        <div className="flex h-full flex-col gap-2 overflow-auto p-4">
          <button
            type="button"
            aria-current={at === -1}
            onClick={() => go(-1)}
            className="flex items-center gap-3 rounded-lg border bg-card p-3 text-left text-sm hover:bg-accent aria-current:shadow-sm aria-current:on-main"
          >
            <span className="text-muted-foreground">Input</span>
            <span className="truncate font-mono text-[13px]">{ports[DATA] || "not chosen"}</span>
          </button>
          {ops.map((item, index) => {
            const broken = errorsOf(index).length > 0;
            const count = Object.keys(schemas[index + 1] ?? {}).length;
            return (
              <div key={index} className="group relative">
                <button
                  type="button"
                  aria-current={at === index}
                  onClick={() => go(index)}
                  className="flex w-full items-start gap-3 rounded-lg border bg-card p-3 text-left text-sm hover:bg-accent aria-current:shadow-sm aria-current:on-main"
                >
                  <Badge variant={broken ? "destructive" : "secondary"} className="mt-px tabular-nums">
                    {index + 1}
                  </Badge>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="font-bold">{opTitle(item)}</span>
                      <span className="shrink-0 text-xs text-muted-foreground group-focus-within:invisible group-hover:invisible">
                        {broken ? "error" : count ? plural(count, "column") : ""}
                      </span>
                    </span>
                    <span className="block truncate font-mono text-xs text-muted-foreground">{opSummary(item)}</span>
                  </span>
                </button>
                {!locked && (
                  <div className="absolute top-1.5 right-1.5 flex opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
                    <IconButton
                      size="icon-xs"
                      label="Move up"
                      disabled={index === 0}
                      onClick={() => swap(index, index - 1)}
                    >
                      <ArrowUpIcon />
                    </IconButton>
                    <IconButton
                      size="icon-xs"
                      label="Move down"
                      disabled={index === ops.length - 1}
                      onClick={() => swap(index, index + 1)}
                    >
                      <ArrowDownIcon />
                    </IconButton>
                    <IconButton size="icon-xs" label="Remove the step" onClick={() => remove(index)}>
                      <Trash2Icon />
                    </IconButton>
                  </div>
                )}
              </div>
            );
          })}
          {!locked && (
            <Popover open={adding} onOpenChange={setAdding}>
              <PopoverTrigger asChild>
                <Button variant="outline" size="sm">
                  <PlusIcon /> Add a step{at < ops.length - 1 ? ` after ${at + 1 || "the input"}` : ""}
                </Button>
              </PopoverTrigger>
              <PopoverContent className="w-80 p-0" align="start">
                <Command>
                  <CommandInput placeholder="Find a step…" />
                  <CommandList>
                    <CommandEmpty>No such step</CommandEmpty>
                    {Object.entries(OPS).map(([key, info]) => (
                      <CommandItem
                        key={key}
                        value={`${info.title} ${key} ${info.hint}`}
                        onSelect={() => {
                          insert({ [key]: info.start((after.length ? after : before).map((column) => column.name)) });
                          setAdding(false);
                        }}
                      >
                        <span>
                          <span className="block">{info.title}</span>
                          <span className="block text-xs text-muted-foreground">{info.hint}</span>
                        </span>
                      </CommandItem>
                    ))}
                  </CommandList>
                </Command>
              </PopoverContent>
            </Popover>
          )}
        </div>
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel id="work" minSize={360}>
        <ResizablePanelGroup orientation="vertical">
          <ResizablePanel id="form" defaultSize="45" minSize={120}>
            <div className="h-full overflow-auto p-6">
              <div className="mx-auto max-w-3xl space-y-5">
                {op ? (
                  <>
                    <div>
                      <h1 className="text-lg font-extrabold">{opTitle(op)}</h1>
                      <p className="text-sm text-muted-foreground">
                        Step {at + 1} · {OPS[opKey(op)]?.hint}
                      </p>
                    </div>
                    <OpForm
                      key={`${node.name}-${at}-${opKey(op)}`}
                      op={op}
                      columns={before}
                      errors={errorsOf(at)}
                      variables={variables}
                      ports={ports}
                      onWire={wire}
                      written={written}
                      disabled={Boolean(locked)}
                      onChange={(next) =>
                        save(
                          ops.map((item, index) => (index === at ? next : item)),
                          `op.${node.name}.${at}`,
                        )
                      }
                    />
                  </>
                ) : (
                  <EmptyState
                    icon={WorkflowIcon}
                    title={ops.length ? "The input, before any step" : "No steps yet"}
                    className="border-0 bg-transparent"
                  >
                    {ops.length
                      ? "Choose a step on the left to edit it."
                      : "Add a step on the left, or use the plus beside a column below."}
                  </EmptyState>
                )}
              </div>
            </div>
          </ResizablePanel>
          <ResizableHandle />
          <ResizablePanel id="data" minSize={120}>
            <Tabs defaultValue="data" className="h-full gap-0 bg-card">
              <div className="flex h-11 shrink-0 items-center gap-3 border-b bg-card px-4">
                <TabsList variant="line">
                  <TabsTrigger value="data">Data</TabsTrigger>
                  <TabsTrigger value="schema">Schema</TabsTrigger>
                  <TabsTrigger value="yaml">YAML</TabsTrigger>
                  <TabsTrigger value="code">Code</TabsTrigger>
                </TabsList>
                {op && (
                  <ToggleGroup
                    type="single"
                    size="sm"
                    variant="outline"
                    value={side}
                    onValueChange={(value) => value && setSide(value as "before" | "after")}
                    className="ml-auto"
                  >
                    <ToggleGroupItem value="before">Before</ToggleGroupItem>
                    <ToggleGroupItem value="after">After step {at + 1}</ToggleGroupItem>
                  </ToggleGroup>
                )}
              </div>
              <TabsContent value="data" className="min-h-0">
                {ports[DATA] ? (
                  <PreviewPane
                    className="h-full"
                    request={{ node: node.name, ops: op && side === "before" ? at : at + 1, rows: 200 }}
                    header={header}
                    {...(side === "after" ? { marked: added } : {})}
                  />
                ) : (
                  <p className="p-6 text-center text-sm text-muted-foreground">
                    Wire a dataset to the input data first, on the canvas or in the inspector
                  </p>
                )}
              </TabsContent>
              <TabsContent value="schema" className="min-h-0 overflow-auto p-4">
                <ul className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2 lg:grid-cols-3">
                  {(side === "before" || !op ? before : after).map((column) => (
                    <li key={column.name} className="flex justify-between gap-3 border-b border-border/20 py-1.5">
                      <span className="truncate font-mono text-[13px]">{column.name}</span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {column.type}
                        {op && side === "after" && added.has(column.name) && " · new"}
                      </span>
                    </li>
                  ))}
                </ul>
              </TabsContent>
              <TabsContent value="yaml" className="min-h-0">
                <NodeText node={node} />
              </TabsContent>
              <TabsContent value="code" className="min-h-0">
                <NodeCode name={node.name} />
              </TabsContent>
            </Tabs>
          </ResizablePanel>
        </ResizablePanelGroup>
      </ResizablePanel>
    </ResizablePanelGroup>
  );
}

function NodeText({ node }: { node: FlowNode }) {
  const text = useFlowDocument((state) => state.files[node.file] ?? "");
  const line = text.split("\n").findIndex((item) => item.startsWith(`  ${node.name}:`)) + 1;
  return (
    <Suspense fallback={<Skeleton className="m-4 h-32" />}>
      <CodeEditor path={node.file} value={text} readOnly line={line} />
    </Suspense>
  );
}

function NodeCode({ name }: { name: string }) {
  const { path, query } = useEnvironment();
  const overrides = useOverrides();
  const { data, error } = useQuery({
    queryKey: ["code", path.project, query.env, name, overrides],
    queryFn: async () =>
      (await codeGet({ path, query, body: { node: name, overrides }, throwOnError: true })).data.code,
    retry: false,
  });
  if (error) return <p className="p-4 text-sm text-muted-foreground">{errorText(error)}</p>;
  return (
    <Suspense fallback={<Skeleton className="m-4 h-32" />}>
      <CodeEditor path="step.py" value={data ?? ""} readOnly />
    </Suspense>
  );
}

function SqlEditor({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const edit = useFlowDocument((state) => state.edit);
  const files = useFlowDocument((state) => state.files);
  const check = useCheck();
  const columnsOf = useColumnsOf();
  const errors = (check.data?.diagnostics ?? []).filter((item) => item.node === node.name);
  const inputs = node.inputs.map((slot) => [slot.port, slot.data] as const);
  const written = node.outputs.map((slot) => slot.data);
  const others = graphDerive(files).nodes.filter(
    (other) =>
      other.role === "dataset" &&
      other.kind === "table" &&
      !written.includes(other.name) &&
      !inputs.some(([, data]) => data === other.name),
  );
  return (
    <ResizablePanelGroup orientation="horizontal" className="h-full">
      <ResizablePanel
        id="tables"
        defaultSize={280}
        minSize={200}
        maxSize="40%"
        groupResizeBehavior="preserve-pixel-size"
      >
        <div className="h-full space-y-5 overflow-auto p-4 text-sm">
          {inputs.map(([port, data]) => (
            <div key={port}>
              <div className="mb-1 font-mono text-[13px] font-bold">
                {port} {port !== data && <span className="font-normal text-muted-foreground">= {data}</span>}
              </div>
              <ul>
                {columnsOf(data).map((column) => (
                  <li key={column.name} className="flex justify-between gap-2 py-0.5 font-mono text-xs">
                    <span className="truncate">{column.name}</span>
                    <span className="shrink-0 text-muted-foreground">{column.type}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {!locked && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="sm">
                  <PlusIcon /> Add a table
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="max-h-72 overflow-auto">
                {others.map((other) => (
                  <DropdownMenuItem
                    key={other.name}
                    className="font-mono text-[13px]"
                    onSelect={() => edit((before) => edgeAdd(before, other.name, node.name, "+"))}
                  >
                    {other.name}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel id="work" minSize={360}>
        <ResizablePanelGroup orientation="vertical">
          <ResizablePanel id="query" defaultSize="50" minSize={120}>
            <div className="flex h-full flex-col">
              <Suspense fallback={<Skeleton className="m-4 h-32" />}>
                <CodeEditor
                  path="query.sql"
                  value={textOf(node.value.query)}
                  readOnly={Boolean(locked)}
                  onChange={(text) =>
                    edit((before) => nodeSet(before, node.name, ["query"], text), `query.${node.name}`)
                  }
                  className="flex-1"
                />
              </Suspense>
              {errors.map((item) => (
                <p key={item.message} className="shrink-0 border-t px-4 py-2 text-sm text-destructive-ink" role="alert">
                  {item.message}
                </p>
              ))}
            </div>
          </ResizablePanel>
          <ResizableHandle />
          <ResizablePanel id="data" minSize={120}>
            <PreviewPane className="h-full" request={{ node: node.name, rows: 200 }} />
          </ResizablePanel>
        </ResizablePanelGroup>
      </ResizablePanel>
    </ResizablePanelGroup>
  );
}
