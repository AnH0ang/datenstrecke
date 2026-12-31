import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlayIcon, PlusIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { edgeAdd, type FlowNode, useFlowDocument, useFlowGraph, useOverrides } from "@/entities/flow";
import { word } from "@/shared/i18n";
import { shortcutKeys, useCommands } from "@/shared/lib/commands";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Kbd } from "@datenstrecke/ui/components/kbd";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@datenstrecke/ui/components/resizable";
import { SourceEditor } from "@/widgets/code-editor";
import { PreviewPane, type Trial } from "@/widgets/data-table";
import { columnsJoin, SamplePicker, useColumnsOf, useSample, useVariables } from "@/widgets/node-form";

/** Rows of a python transform, on request: its code may take long, and half of it is no code. */
function TrialPane({
  node,
  trial,
  edited,
  sample,
  picker,
  onRun,
}: {
  node: FlowNode;
  trial: Trial | null;
  /** Whether the text is another one than that of the trial. */
  edited: boolean;
  sample: ReturnType<typeof useSample>["request"];
  picker: ReactNode;
  onRun: () => void;
}) {
  const run = (
    <>
      {picker}
      {trial && edited && (
        <span className="text-xs text-muted-foreground">
          <Trans>Edited since the last run</Trans>
        </span>
      )}
      <Button size="xs" onClick={onRun}>
        <PlayIcon />{" "}
        <Trans>
          Run
          <Kbd className="bg-transparent text-inherit">{shortcutKeys("mod+enter").join("")}</Kbd>
        </Trans>
      </Button>
    </>
  );
  if (trial)
    return (
      <PreviewPane
        className="h-full"
        request={{ node: node.name, rows: 1000, ...sample }}
        trial={trial}
        actions={run}
      />
    );
  return (
    <div className="flex h-full flex-col bg-card">
      <div className="flex min-h-10 shrink-0 items-center justify-end gap-2 border-b px-4 py-1.5">{run}</div>
      <p className="p-6 text-center text-sm text-muted-foreground">
        <Trans>Run the code to see its first rows. It reads a sample of the inputs and writes nothing.</Trans>
      </p>
    </div>
  );
}

/** The editor of a transform that is a text: an sql statement, or the code of a python transform. */
export function TextEditor({ node, locked }: { node: FlowNode; locked: string | undefined }) {
  const edit = useFlowDocument((state) => state.edit);
  const graph = useFlowGraph();
  const overrides = useOverrides();
  const { project, allowed } = useEnvironment();
  const columnsOf = useColumnsOf();
  const variables = useVariables();
  const sample = useSample(project, node.name);
  const picker = (
    <SamplePicker
      value={sample.setting}
      onChange={sample.setSetting}
      columns={columnsJoin(node.inputs.map((slot) => columnsOf(slot.data)))}
      variables={variables}
    />
  );
  const [trial, setTrial] = useState<Trial | null>(null);
  const python = node.type === "python";
  // A new input of code is a new argument, so it takes the scope for code.
  const fixed = locked ?? (python ? allowed("code:write") : undefined);
  const run = () => setTrial({ at: Date.now(), overrides });
  useCommands([
    {
      id: "code:run",
      title: t`Run the code on the first rows`,
      group: "Page",
      shortcut: "mod+enter",
      run,
      disabled: python ? allowed("dataset:preview") : t`Only a python transform runs on request`,
    },
  ]);
  const used = [...node.inputs, ...node.outputs].map((slot) => slot.data);
  const others = (kind: string | null | undefined) =>
    graph.nodes.filter(
      (other) => other.role === "dataset" && (!kind || other.kind === kind) && !used.includes(other.name),
    );
  const choice = (label: string, port: string, kind: string | null | undefined) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm">
          <PlusIcon /> {label}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-h-72 overflow-auto">
        {others(kind).map((other) => (
          <DropdownMenuItem
            key={other.name}
            className="font-mono text-[0.8125rem]"
            onSelect={() => edit((before) => edgeAdd(before, other.name, node.name, port))}
          >
            {other.name}
          </DropdownMenuItem>
        ))}
        {others(kind).length === 0 && (
          <DropdownMenuItem disabled>
            <Trans>No other dataset fits</Trans>
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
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
          {node.inputs.map((slot) => (
            <div key={slot.port}>
              <div className="mb-1 font-mono text-[0.8125rem] font-bold">
                {slot.port}{" "}
                {slot.data && slot.port !== slot.data && (
                  <span className="font-normal text-muted-foreground">= {slot.data}</span>
                )}
              </div>
              {!slot.data && !locked && choice(t`Choose a ${word(slot.kind ?? "dataset")}`, slot.port, slot.kind)}
              <ul>
                {columnsOf(slot.data).map((column) => (
                  <li key={column.name} className="flex justify-between gap-2 py-0.5 font-mono text-xs">
                    <span className="truncate">{column.name}</span>
                    <span className="max-w-1/2 shrink-0 truncate text-muted-foreground" title={column.type}>
                      {column.type}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {!fixed && node.more && choice(python ? t`Add an input` : t`Add a table`, "+", node.more.kind)}
        </div>
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel id="work" minSize={360}>
        <ResizablePanelGroup orientation="vertical">
          <ResizablePanel id="query" defaultSize={python ? "60" : "50"} minSize={120}>
            <SourceEditor node={node} locked={locked} {...(python ? { onRun: run } : {})} />
          </ResizablePanel>
          <ResizableHandle />
          <ResizablePanel id="data" minSize={120}>
            {python ? (
              <TrialPane
                node={node}
                trial={trial}
                edited={trial?.overrides !== overrides}
                sample={sample.request}
                picker={picker}
                onRun={run}
              />
            ) : (
              <PreviewPane
                className="h-full"
                profiled
                request={{ node: node.name, rows: 1000, ...sample.request }}
                actions={picker}
              />
            )}
          </ResizablePanel>
        </ResizablePanelGroup>
      </ResizablePanel>
    </ResizablePanelGroup>
  );
}
