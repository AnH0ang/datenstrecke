import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  CopyIcon,
  ExternalLinkIcon,
  GripVerticalIcon,
  MoreHorizontalIcon,
  PanelRightCloseIcon,
  PencilIcon,
  SparklesIcon,
  SquarePenIcon,
  WorkflowIcon,
} from "lucide-react";
import { type ReactNode, Suspense } from "react";
import { parseDocument } from "yaml";

import { typeShort } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import {
  columnRename,
  datasetAdd,
  flowDescribe,
  type FlowGraph,
  flowName,
  type FlowNode,
  isSingle,
  isTestable,
  NodeTile,
  nodeSet,
  useFlowDocument,
  useOverrides,
  type Value,
} from "@/entities/flow";
import { CheckList } from "@/entities/run";
import { type CheckRunOutput, codeGet, errorText, type NodeState } from "@/shared/api";
import { word } from "@/shared/i18n";
import { ActionButton, EmptyState, IconButton, MarkdownLine, StatusBadge } from "@/shared/kit";
import { listed } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldLabel } from "@datenstrecke/ui/components/field";
import { ScrollArea } from "@datenstrecke/ui/components/scroll-area";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { Textarea } from "@datenstrecke/ui/components/textarea";
import { CodeEditor, SourceEditor } from "@/widgets/code-editor";
import { missingIn, namesIn } from "@/widgets/assistant";
import { CheckEditor, NodeForm, opSummary, opTitle, useVariables } from "@/widgets/node-form";

import type { statusOf } from "../model/cards";

type Props = {
  node: FlowNode | undefined;
  graph: FlowGraph;
  flow: string;
  selected: number;
  status: ReturnType<typeof statusOf> | undefined;
  state: NodeState | undefined;
  check: CheckRunOutput | undefined;
  locked: string | undefined;
  tab: string | undefined;
  onTab: (tab: string | undefined) => void;
  /** Left out where the pane around it has the button. */
  onClose?: (() => void) | undefined;
  onRename: () => void;
  /** Rename a column of the dataset, and everything after it that names the column. */
  onColumnRename: (column: string) => void;
  /** Asks the assistant for descriptions or drafts, with the words of the question. Left out for who has no assistant. */
  onDescribe: ((question: string) => void) | undefined;
  menu: ReactNode;
};

const STYLE = { lineWidth: 100, indentSeq: true, flowCollectionPadding: false } as const;

/**
 * The selected node. A dataset has its settings, its schema and its checks. A transform has its ports and
 * settings, and its code. With nothing selected, the flow itself.
 */
export function Inspector(props: Props) {
  const { node, selected } = props;
  if (selected > 1) {
    return (
      <Shell title={t`${selected} nodes`} onClose={props.onClose}>
        <p className="p-4 text-sm text-muted-foreground">
          <Trans>Build, group, copy or delete them together from the menu of any of them.</Trans>
        </p>
      </Shell>
    );
  }
  return node ? <NodeInspector key={node.name} {...props} node={node} /> : <FlowInspector {...props} />;
}

const Shell = ({
  title,
  icon,
  actions,
  onClose,
  children,
}: {
  title: ReactNode;
  icon?: ReactNode;
  actions?: ReactNode;
  onClose: (() => void) | undefined;
  children: ReactNode;
}) => (
  <aside className="flex h-full min-w-0 flex-col bg-card" aria-label={t`Inspector`} data-guide="inspector">
    <div className="flex h-12 shrink-0 items-center gap-2 border-b px-4">
      {icon}
      <div className="flex min-w-0 flex-1 items-center gap-2">{title}</div>
      {actions}
      {onClose && (
        <IconButton label={t`Close the inspector`} onClick={onClose}>
          <PanelRightCloseIcon />
        </IconButton>
      )}
    </div>
    {children}
  </aside>
);

/** What has no description yet, and the way to let the assistant propose some. */
function Undescribed({
  graph,
  names,
  check,
  locked,
  question,
  onDescribe,
}: Pick<Props, "graph" | "check" | "locked" | "onDescribe"> & { names: string[]; question: string }) {
  const missing = missingIn(graph, check?.schemas ?? {}, names);
  const nodes = missing.filter((item) => item.own).length;
  const columns = missing.reduce((sum, item) => sum + item.columns.length, 0);
  if (!missing.length || !check || !onDescribe) return null;
  const parts = [
    ...(nodes ? [plural(nodes, { one: "# node", other: "# nodes" })] : []),
    ...(columns ? [plural(columns, { one: "# column", other: "# columns" })] : []),
  ];
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-muted-foreground">
        <Trans>Without a description: {listed(parts)}</Trans>
      </span>
      <ActionButton size="sm" variant="secondary" blocked={locked} onClick={() => onDescribe(question)}>
        <SparklesIcon /> <Trans>Describe</Trans>
      </ActionButton>
    </div>
  );
}

/** The way to let the assistant draft something for the node, which a person then takes or leaves out. */
const Drafting = ({
  text,
  action,
  question,
  locked,
  onDescribe,
}: Pick<Props, "locked" | "onDescribe"> & { text: string; action: string; question: string }) =>
  onDescribe && (
    <div className="flex items-center justify-between gap-3 text-sm">
      <span className="text-muted-foreground">{text}</span>
      <ActionButton size="sm" variant="secondary" blocked={locked} onClick={() => onDescribe(question)}>
        <SparklesIcon /> {action}
      </ActionButton>
    </div>
  );

function FlowInspector({ graph, flow, locked, check, onClose, onDescribe }: Props) {
  const { files, edit } = useFlowDocument();
  const file = flow || (graph.flows.length === 1 ? graph.flows[0]?.file : undefined);
  const about = graph.flows.find((item) => item.file === file);
  // A broken report stops no build.
  const found = check?.diagnostics.filter((item) => !item.file.startsWith("reports/")) ?? [];
  const errors = found.filter((item) => item.severity === "error").length;
  const warnings = found.length - errors;
  return (
    <Shell
      icon={<WorkflowIcon className="size-4 text-muted-foreground" />}
      title={<span className="truncate font-bold">{about ? flowName(about.file) : t`All flows`}</span>}
      onClose={onClose}
    >
      <div className="space-y-5 overflow-auto p-4 text-sm">
        {about ? (
          <Field>
            <FieldLabel htmlFor="flow-description">
              <Trans>Description</Trans>
            </FieldLabel>
            <Textarea
              id="flow-description"
              value={about.description}
              disabled={Boolean(locked)}
              placeholder={t`What this flow is for`}
              onChange={(event) => edit(() => flowDescribe(files, about.file, event.target.value), "flow.description")}
            />
          </Field>
        ) : (
          <ul className="space-y-3">
            {graph.flows.map((item) => (
              <li key={item.file}>
                <Link
                  to="."
                  search={(before: object) => ({ ...before, flow: item.file })}
                  className="font-mono text-[0.8125rem] font-bold hover:underline"
                >
                  {flowName(item.file)}
                </Link>
                <p className="text-muted-foreground">
                  <MarkdownLine text={item.description || t`No description`} />
                </p>
              </li>
            ))}
          </ul>
        )}
        <Undescribed
          graph={graph}
          names={namesIn(graph, file ?? "")}
          check={check}
          locked={locked}
          question={
            about
              ? t`Describe the datasets, transforms and columns of ${flowName(about.file)} that have no description.`
              : t`Describe the datasets, transforms and columns that have no description.`
          }
          onDescribe={onDescribe}
        />
        <p className="text-muted-foreground">
          {errors
            ? plural(errors, { one: "# problem to fix before a build.", other: "# problems to fix before a build." })
            : warnings
              ? plural(warnings, {
                  one: "The check has # warning, which stops no build.",
                  other: "The check has # warnings, which stop no build.",
                })
              : check
                ? t`The check found no problem.`
                : t`Checking…`}{" "}
          <Trans>
            Select a dataset to see its schema and its checks, or a transform to see what it reads and writes.
          </Trans>
        </p>
      </div>
    </Shell>
  );
}

/** The ops of a query transform. Each opens the query builder at its step. */
function StepList({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { project, env } = useEnvironment();
  const ops = Array.isArray(node.value.ops) ? (node.value.ops as Value[]) : [];
  return (
    <div className="space-y-2">
      <div className="mb-3 text-sm leading-snug font-bold">
        <Trans>Steps</Trans>
      </div>
      {ops.map((op, index) => (
        <Link
          key={index}
          to="/projects/$project/edit/$node"
          params={{ project, node: node.name }}
          search={{ env, step: index } as never}
          className="flex items-start gap-3 rounded-lg border bg-secondary-background p-3 text-sm hover:bg-accent"
        >
          <Badge variant="secondary" className="mt-px min-w-7 tabular-nums">
            {index + 1}
          </Badge>
          <span className="min-w-0">
            <span className={cn("block font-bold", op.enabled === false && "text-muted-foreground line-through")}>
              {opTitle(op)}
            </span>
            <span className="block truncate font-mono text-xs text-muted-foreground">{opSummary(op)}</span>
            {op.comment ? <span className="mt-1 line-clamp-2 block text-xs">{textOf(op.comment)}</span> : null}
          </span>
        </Link>
      ))}
      <Button asChild variant="outline" size="sm" className="w-full">
        <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
          <SquarePenIcon />{" "}
          {locked ? t`Open the steps` : ops.length ? t`Open the query builder` : t`Add the first step`}
        </Link>
      </Button>
    </div>
  );
}

function CodeTab({ name }: { name: string }) {
  const { path, query } = useEnvironment();
  const overrides = useOverrides();
  const { data, error } = useQuery({
    queryKey: ["code", path.project, query.env, name, overrides],
    queryFn: async () =>
      (await codeGet({ path, query, body: { node: name, overrides }, throwOnError: true })).data.code,
    retry: false,
  });
  if (error) return <p className="p-4 text-sm text-muted-foreground">{errorText(error)}</p>;
  if (data === undefined) return <Skeleton className="m-4 h-40" />;
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b px-4 py-2 text-xs text-muted-foreground">
        <Trans>Paste it into a python transform to go on in code.</Trans>
        <IconButton label={t`Copy`} onClick={() => void navigator.clipboard.writeText(data)}>
          <CopyIcon />
        </IconButton>
      </div>
      <CodeEditor path="step.py" value={data} readOnly className="flex-1" />
    </div>
  );
}

/** The code of a python transform, where a click on the transform leads. */
function SourceTab({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { project, env } = useEnvironment();
  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b px-4 py-2 text-xs text-muted-foreground">
        <Trans>Arguments are the inputs, the result is the output.</Trans>
        <Button asChild variant="outline" size="xs">
          <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
            <SquarePenIcon /> <Trans>Full editor</Trans>
          </Link>
        </Button>
      </div>
      <SourceEditor node={node} locked={locked} wrap className="flex-1" />
    </div>
  );
}

/** The entry of the node in its file. A dataset that only an output names gets its entry with the first line. */
function YamlTab({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { files, edit } = useFlowDocument();
  const section = node.role === "dataset" ? "datasets" : "transforms";
  const document = parseDocument(files[node.file] ?? "", { version: "1.2" });
  const text = parseDocument("");
  text.contents = (node.declared ? document.getIn([section, node.name], true) : null) as never;
  return (
    <CodeEditor
      path="node.txt.yaml"
      value={node.declared ? text.toString(STYLE) : ""}
      readOnly={Boolean(locked)}
      onChange={(next) => {
        const parsed = parseDocument(next, { version: "1.2" });
        const value = parsed.toJS() as unknown;
        if (parsed.errors.length || typeof value !== "object" || value === null) return;
        edit((before) => {
          if (!node.declared) return datasetAdd(before, node.file, node.name, value as Value);
          const whole = parseDocument(before[node.file] ?? "", { version: "1.2" });
          whole.setIn([section, node.name], parsed.contents);
          return { ...before, [node.file]: whole.toString(STYLE) };
        }, `yaml.${node.name}`);
      }}
    />
  );
}

function SchemaTab({
  node,
  graph,
  check,
  locked,
  onColumnRename,
  onDescribe,
}: Pick<Props, "graph" | "check" | "locked" | "onColumnRename" | "onDescribe"> & { node: FlowNode }) {
  const edit = useFlowDocument((state) => state.edit);
  const columns = Object.entries(check?.schemas[node.name] ?? {});
  const described = (node.value.columns ?? {}) as Record<string, string>;
  // Only a query and a typed table make their columns in a place that can be edited here.
  const renames = !locked && columnRename(graph, node.name, "", "") !== null;
  if (!columns.length) {
    return (
      <EmptyState icon={GripVerticalIcon} title={t`Not known yet`} className="border-0">
        {node.kind === "model"
          ? t`A model has features instead of a schema. Open its page to see them.`
          : t`The schema shows once what writes it is valid, or after its first build.`}
      </EmptyState>
    );
  }
  return (
    <div className="space-y-3 px-4 py-3 text-sm">
      <Undescribed
        graph={graph}
        names={[node.name]}
        check={check}
        locked={locked}
        question={t`Describe \`${node.name}\` and its columns, as far as they have no description.`}
        onDescribe={onDescribe}
      />
      <table className="w-full text-sm">
        <tbody>
          {columns.map(([name, type]) => (
            <tr key={name} className="group/column border-b border-border/20 last:border-b-0">
              <td className="py-1.5 pr-3 font-mono text-[0.8125rem]">
                {renames ? (
                  <button
                    type="button"
                    className="flex items-center gap-1.5 text-left hover:underline"
                    title={t`Rename it here and in everything after`}
                    onClick={() => onColumnRename(name)}
                  >
                    {name}
                    <PencilIcon className="size-3 shrink-0 opacity-0 group-hover/column:opacity-60" aria-hidden />
                  </button>
                ) : (
                  name
                )}
              </td>
              <td className="pr-3 text-xs whitespace-nowrap text-muted-foreground" title={type}>
                {typeShort(type)}
              </td>
              <td className="w-1/2">
                <input
                  className="w-full truncate bg-transparent text-xs outline-none placeholder:text-muted-foreground/60 focus-visible:underline"
                  placeholder={locked ? "" : t`Describe`}
                  aria-label={t`Description of ${name}`}
                  disabled={Boolean(locked)}
                  value={described[name] ?? ""}
                  onChange={(event) => {
                    const { [name]: _, ...rest } = described;
                    const next = event.target.value ? { ...rest, [name]: event.target.value } : rest;
                    edit(
                      (files) => nodeSet(files, node.name, ["columns"], Object.keys(next).length ? next : undefined),
                      `columns.${name}`,
                    );
                  }}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function NodeInspector({
  node,
  graph,
  status,
  state,
  check,
  locked,
  tab,
  onTab,
  onClose,
  onRename,
  onColumnRename,
  onDescribe,
  menu,
}: Props & { node: FlowNode }) {
  const { project, env } = useEnvironment();
  const edit = useFlowDocument((store) => store.edit);
  const variables = useVariables();
  const errors = check?.diagnostics.filter((item) => item.node === node.name) ?? [];
  const checks = Array.isArray(node.value.checks) ? (node.value.checks as Value[]) : [];
  const own = Object.entries(check?.schemas[node.name] ?? {}).map(([name, type]) => ({ name, type }));
  const data = node.role === "dataset";
  const broken = errors.some((item) => item.severity === "error");
  const exportable = !data && (node.type === "query" || node.type === "sql" || isSingle(node.type));
  const source = !data && node.type === "python" && node.value.code !== undefined;
  // The first one opens with the node.
  const offered = data
    ? ["form", "schema", "checks", "yaml"]
    : source
      ? ["code", "form", "yaml"]
      : ["form", "yaml", ...(exportable ? ["code"] : [])];
  const current = tab && offered.includes(tab) ? tab : offered[0];
  const page = node.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node";
  return (
    <Shell
      icon={<NodeTile type={data ? node.kind || "table" : node.type} />}
      title={
        <button
          type="button"
          className="truncate font-mono text-[0.8125rem] font-bold enabled:hover:underline"
          onClick={onRename}
          disabled={Boolean(locked)}
          title={locked ? "" : t`Rename`}
        >
          {node.name}
        </button>
      }
      actions={
        <>
          {data && (
            <IconButton label={node.kind === "model" ? t`Open the model page` : t`Open the dataset page`} asChild>
              <Link to={page} params={{ project, node: node.name }} search={{ env }}>
                <ExternalLinkIcon />
              </Link>
            </IconButton>
          )}
          {menu ?? <MoreHorizontalIcon />}
        </>
      }
      onClose={onClose}
    >
      <Tabs
        value={current ?? "form"}
        onValueChange={(next) => onTab(next === offered[0] ? undefined : next)}
        className="min-h-0 flex-1 gap-0"
      >
        <div className="shrink-0 space-y-2 border-b px-4 pt-3">
          {status && (
            <div className="flex items-center gap-2">
              {/* A node that the check has not seen yet has no state to show. */}
              {(broken || status.state) && (
                <StatusBadge tone={broken ? "destructive" : status.tone} className="max-w-full">
                  <span className="truncate">{broken ? t`Has errors` : status.state}</span>
                </StatusBadge>
              )}
              <Badge variant="secondary" className="font-mono font-normal">
                {data ? word(node.kind) : node.type}
              </Badge>
              {data && node.writer && (
                <span className="truncate text-xs text-muted-foreground">
                  <Trans>
                    from{" "}
                    <Link
                      to="."
                      search={(before: object) => ({ ...before, node: node.writer?.name })}
                      className="font-mono hover:underline"
                    >
                      {node.writer.name}
                    </Link>
                  </Trans>
                </span>
              )}
            </div>
          )}
          <TabsList variant="line">
            {source && (
              <TabsTrigger value="code">
                <Trans>Code</Trans>
              </TabsTrigger>
            )}
            <TabsTrigger value="form">{data ? t`Settings` : t`Form`}</TabsTrigger>
            {data && (
              <TabsTrigger value="schema">
                <Trans>Schema</Trans>
              </TabsTrigger>
            )}
            {data && (
              <TabsTrigger value="checks">
                <Trans>Checks</Trans>{" "}
                {checks.length > 0 && <span className="text-xs text-muted-foreground">{checks.length}</span>}
              </TabsTrigger>
            )}
            <TabsTrigger value="yaml">YAML</TabsTrigger>
            {exportable && (
              <TabsTrigger value="code">
                <Trans>Code</Trans>
              </TabsTrigger>
            )}
          </TabsList>
        </div>
        <TabsContent value="form" className="min-h-0">
          <ScrollArea className="h-full">
            <div className="p-4">
              <NodeForm node={node} errors={errors} disabled={Boolean(locked)}>
                {node.type === "query" && <StepList node={node} locked={locked} />}
                {isSingle(node.type) && (
                  <Button asChild variant="outline" size="sm">
                    <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
                      <SquarePenIcon /> <Trans>Open it with its rows</Trans>
                    </Link>
                  </Button>
                )}
                {node.type === "sql" && (
                  <Button asChild variant="outline" size="sm">
                    <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
                      <SquarePenIcon /> <Trans>Open the SQL editor</Trans>
                    </Link>
                  </Button>
                )}
              </NodeForm>
              {onDescribe && isTestable(node) && (
                <div className="mt-6 border-t pt-4">
                  <Drafting
                    text={t`A flow test says when this transform gives other rows than it should.`}
                    action={t`Draft flow tests`}
                    question={t`Draft flow tests for \`${node.name}\`.`}
                    locked={locked}
                    onDescribe={onDescribe}
                  />
                </div>
              )}
            </div>
          </ScrollArea>
        </TabsContent>
        <TabsContent value="schema" className="min-h-0 overflow-auto">
          <SchemaTab
            node={node}
            graph={graph}
            check={check}
            locked={locked}
            onColumnRename={onColumnRename}
            onDescribe={onDescribe}
          />
        </TabsContent>
        <TabsContent value="checks" className="min-h-0 space-y-6 overflow-auto p-4">
          <CheckEditor
            node={node.name}
            checks={checks}
            kind={node.kind}
            columns={own}
            errors={errors}
            variables={variables}
            disabled={Boolean(locked)}
            onChange={(next) =>
              edit(
                (files) => nodeSet(files, node.name, ["checks"], next.length ? next : undefined),
                `checks.${node.name}`,
              )
            }
          />
          {state?.snapshot && node.kind === "table" && (
            <Drafting
              text={t`The assistant can choose checks that fit the rows, and say what each is for.`}
              action={t`Draft checks`}
              question={t`Draft checks for \`${node.name}\`.`}
              locked={locked}
              onDescribe={onDescribe}
            />
          )}
          {(state?.checks.length ?? 0) > 0 && (
            <div className="space-y-3 border-t pt-4">
              <h3 className="text-sm font-bold">
                <Trans>Last results</Trans>
              </h3>
              <CheckList checks={state?.checks ?? []} />
            </div>
          )}
        </TabsContent>
        <TabsContent value="yaml" className="min-h-0">
          <Suspense fallback={<Skeleton className="m-4 h-40" />}>
            <YamlTab node={node} locked={locked} />
          </Suspense>
        </TabsContent>
        {source && (
          <TabsContent value="code" className="min-h-0">
            <SourceTab node={node} locked={locked} />
          </TabsContent>
        )}
        {exportable && (
          <TabsContent value="code" className="min-h-0">
            <Suspense fallback={<Skeleton className="m-4 h-40" />}>
              <CodeTab name={node.name} />
            </Suspense>
          </TabsContent>
        )}
      </Tabs>
    </Shell>
  );
}
