import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ArrowUpIcon, SquareIcon } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useRef, useState } from "react";

import { type FlowGraph, NodeTile } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import { rank } from "@/shared/lib/rank";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import type { Assistant } from "../model/use-assistant";

const MOST = 6;

/** The nodes whose name fits what stands after an `@`, the best ones first. */
const named = (graph: FlowGraph, begun: string) =>
  graph.nodes
    .map(({ name }) => ({ name, fit: begun ? rank(name, begun) : 1 }))
    .filter(({ fit }) => fit > 0)
    .toSorted((left, right) => right.fit - left.fit)
    .slice(0, MOST)
    .map(({ name }) => name);

const typeOf = (graph: FlowGraph, name: string) => {
  const node = graph.byName[name];
  return (node?.role === "dataset" ? node.kind : node?.type) || "table";
};

/** The field for a message. `@` offers the names of datasets and transforms. */
export function Composer({
  assistant,
  graph,
  selected,
  children,
}: {
  assistant: Assistant;
  graph: FlowGraph;
  selected: string[];
  /** What to know before somebody writes. */
  children: ReactNode;
}) {
  const { models, model, building, busy, locked } = assistant;
  const field = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [begun, setBegun] = useState<string | null>(null);
  const [at, setAt] = useState(0);
  const names = begun === null ? [] : named(graph, begun);

  const look = (value: string, caret: number) => {
    setText(value);
    setBegun(/(?:^|\s)@(\w*)$/.exec(value.slice(0, caret))?.[1] ?? null);
    setAt(0);
  };
  const complete = (name: string) => {
    const caret = field.current?.selectionStart ?? text.length;
    const start = caret - (begun?.length ?? 0) - 1;
    setText(`${text.slice(0, start)}\`${name}\` ${text.slice(caret)}`);
    setBegun(null);
    field.current?.focus();
  };
  const submit = () => {
    if (!text.trim() || busy) return;
    assistant.send(text.trim());
    setText("");
    setBegun(null);
  };
  const press = (event: KeyboardEvent) => {
    // Enter ends a word that is still being composed, as in Japanese.
    if (event.nativeEvent.isComposing) return;
    const move = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (names.length && move) setAt((at + move + names.length) % names.length);
    else if (names.length && (event.key === "Enter" || event.key === "Tab")) complete(names[at] ?? "");
    else if (begun !== null && event.key === "Escape") setBegun(null);
    else if (event.key === "Enter" && !event.shiftKey) submit();
    else return;
    event.preventDefault();
  };
  return (
    <div className="relative border-t bg-card p-3">
      {names.length > 0 && (
        <div
          id="assistant-names"
          role="listbox"
          aria-label={t`Datasets and transforms`}
          className="absolute inset-x-3 bottom-full mb-1 rounded-lg border bg-popover p-1 shadow-md"
        >
          {names.map((name, index) => (
            <div
              key={name}
              id={`assistant-name-${index}`}
              role="option"
              tabIndex={-1}
              aria-selected={index === at}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-sm border border-transparent px-2 py-1",
                index === at && "border-border on-main",
              )}
              onMouseEnter={() => setAt(index)}
              onMouseDown={(event) => {
                // The field keeps the focus.
                event.preventDefault();
                complete(name);
              }}
            >
              <NodeTile type={typeOf(graph, name)} />
              <span className="truncate font-mono text-[0.8125rem]">{name}</span>
            </div>
          ))}
        </div>
      )}
      {children}
      <div className="rounded-lg border bg-secondary-background has-[textarea:focus-visible]:ring-2 has-[textarea:focus-visible]:ring-ring has-[textarea:focus-visible]:ring-offset-2 has-[textarea:focus-visible]:ring-offset-background">
        {selected.length > 0 && (
          <div className="flex flex-wrap gap-1 px-3 pt-2" title={t`What is selected on the canvas goes along`}>
            {selected.slice(0, 3).map((name) => (
              <Badge key={name} variant="secondary" className="max-w-48 truncate font-mono">
                {name}
              </Badge>
            ))}
            {selected.length > 3 && <Badge variant="secondary">+{selected.length - 3}</Badge>}
          </div>
        )}
        <textarea
          ref={field}
          value={text}
          rows={2}
          aria-label={t`Message to the assistant`}
          role="combobox"
          aria-expanded={names.length > 0}
          aria-controls="assistant-names"
          aria-activedescendant={names.length ? `assistant-name-${at}` : undefined}
          aria-autocomplete="list"
          className="field-sizing-content max-h-48 min-h-16 w-full resize-none bg-transparent px-3 py-2 text-sm outline-none placeholder:text-muted-foreground"
          placeholder={building ? t`Describe a change, or name a dataset with @` : t`Ask about the flow`}
          onChange={(event) => look(event.target.value, event.target.selectionStart)}
          onBlur={() => setBegun(null)}
          onKeyDown={press}
        />
        <div className="flex items-center gap-2 px-2 pb-2">
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            aria-label={t`What the assistant may do`}
            value={building ? "build" : "ask"}
            onValueChange={(value) => value && assistant.setBuilding(value === "build")}
          >
            <ToggleGroupItem value="build" disabled={Boolean(locked)} title={locked ?? t`It changes the flow`}>
              <Trans>Build</Trans>
            </ToggleGroupItem>
            <ToggleGroupItem value="ask" title={t`It only answers`}>
              <Trans>Ask</Trans>
            </ToggleGroupItem>
          </ToggleGroup>
          {models.length > 1 ? (
            <Select value={model?.name ?? ""} onValueChange={assistant.setModel}>
              <SelectTrigger size="sm" className="min-w-0 font-mono text-xs" aria-label={t`Language model`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {models.map((item) => (
                  <SelectItem key={item.name} value={item.name} className="font-mono text-xs">
                    {item.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <span className="truncate font-mono text-xs text-muted-foreground">{model?.name}</span>
          )}
          <div className="ml-auto">
            {busy ? (
              <IconButton label={t`Stop`} variant="outline" onClick={assistant.stop}>
                <SquareIcon />
              </IconButton>
            ) : (
              <IconButton label={t`Send`} variant="default" disabled={!text.trim()} onClick={submit}>
                <ArrowUpIcon />
              </IconButton>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
