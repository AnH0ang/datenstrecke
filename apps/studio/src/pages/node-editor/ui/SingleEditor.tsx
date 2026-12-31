import { Trans } from "@lingui/react/macro";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { DATA, type FlowNode, nodeLabel, useCheck } from "@/entities/flow";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@datenstrecke/ui/components/resizable";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { PreviewPane } from "@/widgets/data-table";
import { columnsJoin, NodeForm, SamplePicker, useColumnsOf, useSample, useVariables } from "@/widgets/node-form";

/** The editor of a transform that is one op: its form, with the rows that it reads and writes below it. */
export function SingleEditor({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const { project } = useEnvironment();
  const check = useCheck();
  const columnsOf = useColumnsOf();
  const variables = useVariables();
  const sample = useSample(project, node.name);
  const [side, setSide] = useState<"before" | "after">("after");
  const errors = (check.data?.diagnostics ?? []).filter((item) => item.node === node.name);
  const source = node.inputs.find((slot) => slot.port === DATA)?.data;
  return (
    <ResizablePanelGroup orientation="vertical" className="h-full">
      <ResizablePanel id="form" defaultSize="55" minSize={120}>
        <div className="h-full overflow-auto p-6">
          <div className="mx-auto max-w-3xl space-y-5">
            <div>
              <h1 className="font-mono text-lg font-extrabold">{node.name}</h1>
              <p className="text-sm text-muted-foreground">
                {node.type} · {nodeLabel(node.type)}
              </p>
            </div>
            <NodeForm node={node} errors={errors} disabled={Boolean(locked)} />
          </div>
        </div>
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel id="data" minSize={120}>
        {source ? (
          <PreviewPane
            key={side}
            className="h-full"
            profiled
            request={{ node: side === "before" ? source : node.name, rows: 1000, ...sample.request }}
            actions={
              <>
                <SamplePicker
                  value={sample.setting}
                  onChange={sample.setSetting}
                  columns={columnsJoin(node.inputs.map((slot) => columnsOf(slot.data)))}
                  variables={variables}
                />
                <ToggleGroup
                  type="single"
                  size="sm"
                  variant="outline"
                  value={side}
                  onValueChange={(value) => value && setSide(value as "before" | "after")}
                >
                  <ToggleGroupItem value="before">
                    <Trans>Before</Trans>
                  </ToggleGroupItem>
                  <ToggleGroupItem value="after">
                    <Trans>After</Trans>
                  </ToggleGroupItem>
                </ToggleGroup>
              </>
            }
          />
        ) : (
          <p className="p-6 text-center text-sm text-muted-foreground">
            <Trans>Choose a dataset for the input data first</Trans>
          </p>
        )}
      </ResizablePanel>
    </ResizablePanelGroup>
  );
}
