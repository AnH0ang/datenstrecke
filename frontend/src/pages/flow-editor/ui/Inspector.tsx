import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  CopyIcon,
  ExternalLinkIcon,
  GripVerticalIcon,
  MoreHorizontalIcon,
  PanelRightCloseIcon,
  SquarePenIcon,
  WorkflowIcon,
} from "lucide-react";
import { type ReactNode, Suspense } from "react";
import { parseDocument } from "yaml";

import { useEnvironment } from "@/entities/environment";
import {
  flowDescribe,
  type FlowGraph,
  flowName,
  type FlowNode,
  NodeIcon,
  nodeSet,
  useFlowDocument,
  useOverrides,
  type Value,
} from "@/entities/flow";
import { CheckList } from "@/entities/run";
import { type CheckRunOutput, codeGet, errorText, type NodeState } from "@/shared/api";
import { EmptyState, IconButton, StatusBadge } from "@/shared/kit";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Field, FieldLabel } from "@/shared/ui/field";
import { ScrollArea } from "@/shared/ui/scroll-area";
import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { Textarea } from "@/shared/ui/textarea";
import { CodeEditor } from "@/widgets/code-editor";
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
  tab: string;
  onTab: (tab: string) => void;
  onClose: () => void;
  onRename: () => void;
  menu: ReactNode;
};

const TABS = ["form", "schema", "checks", "yaml", "code"];

/** The selected node as form, schema, checks, YAML and code. With nothing selected, the flow itself. */
export function Inspector(props: Props) {
  const { node, selected } = props;
  if (selected > 1) {
    return (
      <Shell title={`${selected} nodes`} onClose={props.onClose}>
        <p className="p-4 text-sm text-muted-foreground">
          Build, group, copy or delete them together from the menu of any of them.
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
  onClose: () => void;
  children: ReactNode;
}) => (
  <aside className="flex h-full min-w-0 flex-col bg-background" aria-label="Inspector">
    <div className="flex h-12 shrink-0 items-center gap-2 border-b px-4">
      {icon}
      <div className="flex min-w-0 flex-1 items-center gap-2">{title}</div>
      {actions}
      <IconButton label="Close the inspector" onClick={onClose}>
        <PanelRightCloseIcon />
      </IconButton>
    </div>
    {children}
  </aside>
);

function FlowInspector({ graph, flow, locked, check, onClose }: Props) {
  const { files, edit } = useFlowDocument();
  const file = flow || (graph.flows.length === 1 ? graph.flows[0]?.file : undefined);
  const about = graph.flows.find((item) => item.file === file);
  const errors = check?.diagnostics.filter((item) => item.severity === "error") ?? [];
  return (
    <Shell
      icon={<WorkflowIcon className="size-4 text-muted-foreground" />}
      title={<span className="truncate font-medium">{about ? flowName(about.file) : "All flows"}</span>}
      onClose={onClose}
    >
      <div className="space-y-5 overflow-auto p-4 text-sm">
        {about ? (
          <Field>
            <FieldLabel htmlFor="flow-description">Description</FieldLabel>
            <Textarea
              id="flow-description"
              value={about.description}
              disabled={Boolean(locked)}
              placeholder="What this flow is for"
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
                  className="font-mono text-[13px] font-medium hover:underline"
                >
                  {flowName(item.file)}
                </Link>
                <p className="text-muted-foreground">{item.description || "No description"}</p>
              </li>
            ))}
          </ul>
        )}
        <p className="text-muted-foreground">
          {errors.length
            ? `${errors.length} ${errors.length === 1 ? "problem" : "problems"} to fix before a build.`
            : check
              ? "The check found no problem."
              : "Checking…"}{" "}
          Select a node to see its form, its schema and its data.
        </p>
      </div>
    </Shell>
  );
}

function StepList({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { project, env } = useEnvironment();
  const ops = Array.isArray(node.value.ops) ? (node.value.ops as Value[]) : [];
  return (
    <div className="space-y-2">
      <div className="text-sm font-medium">Steps</div>
      {ops.map((op, index) => (
        <Link
          key={index}
          to="/projects/$project/edit/$node"
          params={{ project, node: node.name }}
          search={{ env, step: index } as never}
          className="flex items-start gap-3 rounded-lg border p-3 text-sm hover:bg-accent"
        >
          <Badge variant="secondary" className="mt-px tabular-nums">
            {index + 1}
          </Badge>
          <span className="min-w-0">
            <span className="block font-medium">{opTitle(op)}</span>
            <span className="block truncate font-mono text-xs text-muted-foreground">{opSummary(op)}</span>
          </span>
        </Link>
      ))}
      <Button asChild variant="outline" size="sm" className="w-full">
        <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
          <SquarePenIcon /> {locked ? "Open the steps" : ops.length ? "Open the query builder" : "Add the first step"}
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
        A valid Python step. Paste it into the steps folder to go on in code.
        <IconButton label="Copy" onClick={() => void navigator.clipboard.writeText(data)}>
          <CopyIcon />
        </IconButton>
      </div>
      <CodeEditor path="step.py" value={data} readOnly className="flex-1" />
    </div>
  );
}

function YamlTab({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { files, edit } = useFlowDocument();
  const document = parseDocument(files[node.file] ?? "", { version: "1.2" });
  const inner = document.getIn(["nodes", node.name], true);
  const text = parseDocument("");
  text.contents = inner as never;
  const shown = text.toString({ lineWidth: 100, indentSeq: true, flowCollectionPadding: false });
  return (
    <CodeEditor
      path="node.txt.yaml"
      value={shown}
      readOnly={Boolean(locked)}
      onChange={(next) => {
        const parsed = parseDocument(next, { version: "1.2" });
        if (parsed.errors.length || typeof parsed.toJS() !== "object") return;
        edit((before) => {
          const whole = parseDocument(before[node.file] ?? "", { version: "1.2" });
          whole.setIn(["nodes", node.name], parsed.contents);
          return {
            ...before,
            [node.file]: whole.toString({ lineWidth: 100, indentSeq: true, flowCollectionPadding: false }),
          };
        }, `yaml.${node.name}`);
      }}
    />
  );
}

function SchemaTab({
  node,
  check,
  locked,
}: {
  node: FlowNode;
  check: CheckRunOutput | undefined;
  locked: string | undefined;
}) {
  const edit = useFlowDocument((state) => state.edit);
  const outputs = Object.entries(check?.schemas[node.name] ?? {});
  const described = (node.value.columns ?? {}) as Record<string, string>;
  if (!outputs.length) {
    return (
      <EmptyState icon={GripVerticalIcon} title="Not known yet" className="border-0">
        {node.kind === "model"
          ? "A model has features instead of a schema. Open its page to see them."
          : "The schema shows once the node is valid, or after its first build."}
      </EmptyState>
    );
  }
  return outputs.map(([output, columns]) => (
    <div key={output} className="px-4 py-3">
      {output && <h3 className="mb-2 font-mono text-[13px] font-medium">{output}</h3>}
      <table className="w-full text-sm">
        <tbody>
          {Object.entries(columns).map(([name, type]) => (
            <tr key={name} className="border-b last:border-b-0">
              <td className="py-1.5 pr-3 font-mono text-[13px]">{name}</td>
              <td className="pr-3 text-xs whitespace-nowrap text-muted-foreground">{type}</td>
              <td className="w-1/2">
                <input
                  className="w-full truncate bg-transparent text-xs outline-none placeholder:text-muted-foreground/60 focus-visible:underline"
                  placeholder={locked ? "" : "Describe"}
                  aria-label={`Description of ${name}`}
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
  ));
}

function NodeInspector({
  node,
  status,
  state,
  check,
  locked,
  tab,
  onTab,
  onClose,
  onRename,
  menu,
}: Props & { node: FlowNode }) {
  const { project, env } = useEnvironment();
  const edit = useFlowDocument((store) => store.edit);
  const variables = useVariables();
  const errors = check?.diagnostics.filter((item) => item.node === node.name) ?? [];
  const checks = Array.isArray(node.value.checks) ? (node.value.checks as Value[]) : [];
  const own = Object.entries(check?.schemas[node.name]?.[node.outputs[0] ?? ""] ?? {}).map(([name, type]) => ({
    name,
    type,
  }));
  const current = TABS.includes(tab) ? tab : "form";
  const exportable = node.type === "query" || node.type === "sql";
  return (
    <Shell
      icon={<NodeIcon type={node.type} className="size-4 shrink-0 text-muted-foreground" />}
      title={
        <button
          type="button"
          className="truncate font-mono text-[13px] font-medium enabled:hover:underline"
          onClick={onRename}
          disabled={Boolean(locked)}
          title={locked ? "" : "Rename"}
        >
          {node.name}
        </button>
      }
      actions={
        <>
          {node.kind !== "receipt" && (
            <IconButton label={node.kind === "model" ? "Open the model page" : "Open the dataset page"} asChild>
              <Link
                to={node.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node"}
                params={{ project, node: node.name }}
                search={{ env }}
              >
                <ExternalLinkIcon />
              </Link>
            </IconButton>
          )}
          {menu ?? <MoreHorizontalIcon />}
        </>
      }
      onClose={onClose}
    >
      <Tabs value={current} onValueChange={onTab} className="min-h-0 flex-1 gap-0">
        <div className="shrink-0 space-y-2 border-b px-4 pt-3">
          {status && (
            <div className="flex items-center gap-2">
              <StatusBadge
                tone={errors.some((item) => item.severity === "error") ? "destructive" : status.tone}
                className="max-w-full"
              >
                <span className="truncate">
                  {errors.some((item) => item.severity === "error") ? "Has errors" : status.state}
                </span>
              </StatusBadge>
              <Badge variant="secondary" className="font-mono font-normal">
                {node.type}
              </Badge>
            </div>
          )}
          <TabsList variant="line" className="-ml-2">
            <TabsTrigger value="form">Form</TabsTrigger>
            <TabsTrigger value="schema">Schema</TabsTrigger>
            <TabsTrigger value="checks">
              Checks {checks.length > 0 && <span className="text-xs text-muted-foreground">{checks.length}</span>}
            </TabsTrigger>
            <TabsTrigger value="yaml">YAML</TabsTrigger>
            {exportable && <TabsTrigger value="code">Code</TabsTrigger>}
          </TabsList>
        </div>
        <TabsContent value="form" className="min-h-0">
          <ScrollArea className="h-full">
            <div className="p-4">
              <NodeForm node={node} errors={errors} disabled={Boolean(locked)}>
                {node.type === "query" && <StepList node={node} locked={locked} />}
                {node.type === "sql" && (
                  <Button asChild variant="outline" size="sm">
                    <Link to="/projects/$project/edit/$node" params={{ project, node: node.name }} search={{ env }}>
                      <SquarePenIcon /> Open the SQL editor
                    </Link>
                  </Button>
                )}
              </NodeForm>
            </div>
          </ScrollArea>
        </TabsContent>
        <TabsContent value="schema" className="min-h-0 overflow-auto">
          <SchemaTab node={node} check={check} locked={locked} />
        </TabsContent>
        <TabsContent value="checks" className="min-h-0 space-y-6 overflow-auto p-4">
          <CheckEditor
            checks={checks}
            type={node.type}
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
          {(state?.checks.length ?? 0) > 0 && (
            <div className="space-y-3 border-t pt-4">
              <h3 className="text-sm font-medium">Last results</h3>
              <CheckList checks={state?.checks ?? []} />
            </div>
          )}
        </TabsContent>
        <TabsContent value="yaml" className="min-h-0">
          <Suspense fallback={<Skeleton className="m-4 h-40" />}>
            <YamlTab node={node} locked={locked} />
          </Suspense>
        </TabsContent>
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
