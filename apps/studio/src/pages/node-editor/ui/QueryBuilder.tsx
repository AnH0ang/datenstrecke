import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { WorkflowIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { DATA, edgeAdd, type FlowNode, nameFree, opKey, useCheck, useFlowDocument, type Value } from "@/entities/flow";
import { EmptyState } from "@/shared/kit";
import { NARROW, useMedia } from "@/shared/lib/hooks";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@datenstrecke/ui/components/resizable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { type ColumnHead, type PickedCell, PreviewPane, usePreview } from "@/widgets/data-table";
import {
  type ColumnInfo,
  columnsJoin,
  OpForm,
  SamplePicker,
  useColumnsOf,
  useSample,
  useVariables,
} from "@/widgets/node-form";

import { useSteps } from "../model/use-steps";
import { CellMenu } from "./CellMenu";
import { ColumnMenu } from "./ColumnMenu";
import { NodeCode, NodeText } from "./NodeSource";
import { StepHead } from "./StepHead";
import { StepList } from "./StepList";

const asColumns = (schema: Record<string, string> | undefined): ColumnInfo[] =>
  Object.entries(schema ?? {}).map(([name, type]) => ({ name, type }));

/** The steps of a query transform, the form of the open one, and the rows before and after it. */
export function QueryBuilder({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { project } = useEnvironment();
  const edit = useFlowDocument((state) => state.edit);
  const check = useCheck();
  const variables = useVariables();
  const columnsOf = useColumnsOf();
  const steps = useSteps(node);
  const sample = useSample(project, node.name);
  const [side, setSide] = useState<"before" | "after">("after");
  const [cell, setCell] = useState<PickedCell | null>(null);
  const narrow = useMedia(NARROW);
  const { at } = steps;
  const op = steps.ops[at];
  const ports = Object.fromEntries(node.inputs.map((slot) => [slot.port, slot.data]));
  /** A join reads an input by its port, so a dataset that it wants becomes an input first. */
  const wire = (data: string) => {
    edit((files) => edgeAdd(files, data, node.name, "+"));
    return nameFree(data, Object.keys(ports));
  };

  const schemas = check.data?.ops[node.name] ?? [];
  // After a step that finds its columns in the data, the check cannot tell them. The first rows can.
  const looked = usePreview(schemas.length && at > 0 && !schemas[at] ? { node: node.name, ops: at, rows: 200 } : null);
  const before = schemas[at]
    ? asColumns(schemas[at])
    : at <= 0
      ? columnsOf(ports[DATA])
      : (looked.data?.grid.columns ?? []);
  const after = asColumns(schemas[at + 1]);
  const errors = (check.data?.diagnostics ?? []).filter((item) => item.node === node.name);
  const errorsOf = (index: number) =>
    errors
      .filter((item) => item.field === `ops.${index}` || item.field.startsWith(`ops.${index}.`))
      .map((item) => ({ ...item, field: item.field.replace(new RegExp(`^ops\\.${index}\\.?`), "") }));
  const added = new Set(
    after.filter((column) => !before.some((item) => item.name === column.name)).map((column) => column.name),
  );
  const earlier = Boolean(op) && side === "before";
  const shown = earlier || !op ? before : after;
  /** A step that starts from the rows on the screen comes where they are: before the open step or after it. */
  const start = (value: Value) => {
    steps.insert(value, earlier ? at : at + 1);
    setSide("after");
  };

  return (
    <ResizablePanelGroup
      key={narrow ? "narrow" : "wide"}
      orientation={narrow ? "vertical" : "horizontal"}
      className="h-full"
    >
      <ResizablePanel
        id="steps"
        defaultSize={narrow ? "28" : 320}
        minSize={narrow ? 96 : 240}
        maxSize={narrow ? "60%" : "40%"}
        groupResizeBehavior="preserve-pixel-size"
      >
        <StepList
          steps={steps}
          input={ports[DATA] ?? ""}
          columns={after.length ? after : before}
          counts={steps.ops.map((_, index) => Object.keys(schemas[index + 1] ?? {}).length)}
          isBroken={(index) => errorsOf(index).length > 0}
          locked={Boolean(locked)}
        />
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel id="work" minSize={narrow ? 240 : 360}>
        <ResizablePanelGroup orientation="vertical">
          <ResizablePanel id="form" defaultSize="45" minSize={120}>
            <div className="h-full overflow-auto p-6">
              <div className="mx-auto max-w-3xl space-y-5">
                {op ? (
                  <>
                    <StepHead
                      key={steps.ids[at]}
                      op={op}
                      number={at + 1}
                      disabled={Boolean(locked)}
                      onChange={(next) => steps.change(at, next)}
                    />
                    <OpForm
                      key={`${node.name}-${steps.ids[at]}-${opKey(op)}`}
                      op={op}
                      columns={before}
                      errors={errorsOf(at)}
                      variables={variables}
                      ports={ports}
                      onWire={wire}
                      outputs={Object.fromEntries(node.outputs.map((slot) => [slot.port, slot.data]))}
                      sample={{
                        node: node.name,
                        ops: at,
                        key: JSON.stringify([node.value.inputs, steps.ops.slice(0, at)]),
                        request: sample.request,
                      }}
                      disabled={Boolean(locked)}
                      onChange={(next) => steps.change(at, next)}
                    />
                  </>
                ) : (
                  <EmptyState
                    icon={WorkflowIcon}
                    title={steps.ops.length ? t`The input, before any step` : t`No steps yet`}
                    className="border-0 bg-transparent"
                  >
                    {steps.ops.length
                      ? t`Choose a step of the list to edit it.`
                      : t`Add a step to the list, or click a value or the button beside a column below.`}
                  </EmptyState>
                )}
              </div>
            </div>
          </ResizablePanel>
          <ResizableHandle />
          <ResizablePanel id="data" minSize={120}>
            <Tabs defaultValue="data" className="h-full gap-0 bg-card">
              <div className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b bg-card px-4 max-md:py-2">
                <TabsList variant="line">
                  <TabsTrigger value="data">
                    <Trans>Data</Trans>
                  </TabsTrigger>
                  <TabsTrigger value="schema">
                    <Trans>Schema</Trans>
                  </TabsTrigger>
                  <TabsTrigger value="yaml">YAML</TabsTrigger>
                  <TabsTrigger value="code">
                    <Trans>Code</Trans>
                  </TabsTrigger>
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
                    <ToggleGroupItem value="before">
                      <Trans>Before</Trans>
                    </ToggleGroupItem>
                    <ToggleGroupItem value="after">
                      <Trans>After step {at + 1}</Trans>
                    </ToggleGroupItem>
                  </ToggleGroup>
                )}
              </div>
              <TabsContent value="data" className="min-h-0">
                {ports[DATA] ? (
                  <PreviewPane
                    className="h-full"
                    profiled
                    request={{ node: node.name, ops: earlier ? at : at + 1, rows: 1000, ...sample.request }}
                    {...(locked
                      ? {}
                      : {
                          header: (column: ColumnHead, content: ReactNode) => (
                            <ColumnMenu column={column} onPick={start}>
                              {content}
                            </ColumnMenu>
                          ),
                          onCell: setCell,
                        })}
                    {...(earlier ? {} : { marked: added })}
                    actions={
                      <SamplePicker
                        value={sample.setting}
                        onChange={sample.setSetting}
                        columns={columnsJoin(Object.values(ports).map(columnsOf))}
                        variables={variables}
                      />
                    }
                  />
                ) : (
                  <p className="p-6 text-center text-sm text-muted-foreground">
                    <Trans>Wire a dataset to the input data first, on the canvas or in the inspector</Trans>
                  </p>
                )}
              </TabsContent>
              <TabsContent value="schema" className="min-h-0 overflow-auto p-4">
                <ul className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2 lg:grid-cols-3">
                  {shown.map((column) => (
                    <li key={column.name} className="flex justify-between gap-3 border-b border-border/20 py-1.5">
                      <span className="truncate font-mono text-[0.8125rem]">{column.name}</span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {column.type}
                        {op && !earlier && added.has(column.name) && ` · ${t`new`}`}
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
      <CellMenu
        cell={cell}
        type={shown.find((column) => column.name === cell?.column)?.type ?? cell?.type ?? ""}
        onPick={start}
        onClose={() => setCell(null)}
      />
    </ResizablePanelGroup>
  );
}
