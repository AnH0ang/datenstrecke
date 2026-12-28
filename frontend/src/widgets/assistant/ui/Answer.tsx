import { isToolUIPart, getToolName, type UIMessage } from "ai";
import { CheckIcon, ChevronRightIcon, CircleAlertIcon, Undo2Icon } from "lucide-react";
import { memo, type ReactNode } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { stringify } from "yaml";

import type { FlowGraph } from "@/entities/flow";
import { ActionButton } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/shared/ui/collapsible";
import { Spinner } from "@/shared/ui/spinner";

import type { Exchange } from "../model/messages";
import { toolTitle } from "../model/tools";
import type { Edited } from "../model/use-assistant";

type Pick = (name: string) => void;

const PROSE =
  "space-y-2 text-sm wrap-break-word [&_a]:underline [&_code]:font-mono [&_code]:text-[0.8125rem] [&_h1]:font-bold [&_h2]:font-bold [&_h3]:font-bold [&_li]:my-0.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-auto [&_pre]:rounded-md [&_pre]:border [&_pre]:bg-secondary-background [&_pre]:p-2 [&_table]:text-xs [&_td]:border [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:px-2 [&_th]:py-1 [&_ul]:list-disc [&_ul]:pl-5";

/** Text of the model. No pictures, because the address of one could carry data to another server. */
const Prose = memo(function Prose({ text, graph, onPick }: { text: string; graph: FlowGraph; onPick: Pick }) {
  return (
    <div className={PROSE}>
      <Markdown
        remarkPlugins={[remarkGfm]}
        disallowedElements={["img"]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          ),
          code: ({ children }) => {
            const name = textOf(children);
            return graph.byName[name] ? (
              <button
                type="button"
                className="font-mono text-[0.8125rem] font-bold hover:underline"
                onClick={() => onPick(name)}
              >
                {name}
              </button>
            ) : (
              <code>{children}</code>
            );
          },
        }}
      >
        {text}
      </Markdown>
    </div>
  );
});

/** One step, as a quiet line. It opens for what was written into the flow, and for what went wrong. */
function ToolLine({ part }: { part: Extract<UIMessage["parts"][number], { toolCallId: string }> }) {
  const input = part.input as { yaml?: string } | undefined;
  const failed = part.state === "output-error";
  const running = part.state !== "output-available" && !failed;
  const detail = failed ? part.errorText : textOf(input?.yaml);
  const title = (
    <>
      {running ? (
        <Spinner className="size-3.5" />
      ) : failed ? (
        <CircleAlertIcon className="size-3.5 shrink-0 text-warning-ink" />
      ) : detail ? (
        <ChevronRightIcon className="size-3.5 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
      ) : (
        <CheckIcon className="size-3.5 shrink-0" />
      )}
      <span className="truncate">{toolTitle(getToolName(part), part.input)}</span>
    </>
  );
  if (!detail || running) {
    return <div className="flex items-center gap-2 text-xs text-muted-foreground">{title}</div>;
  }
  return <Detail title={title}>{detail}</Detail>;
}

/** A quiet line that opens for a text. */
const Detail = ({ title, children }: { title: ReactNode; children: ReactNode }) => (
  <Collapsible>
    <CollapsibleTrigger className="group flex w-full items-center gap-2 text-left text-xs text-muted-foreground hover:text-foreground">
      {title}
    </CollapsibleTrigger>
    <CollapsibleContent>
      <pre className="mt-1 max-h-64 overflow-auto rounded-md border bg-secondary-background p-2 font-mono text-xs whitespace-pre-wrap">
        {children}
      </pre>
    </CollapsibleContent>
  </Collapsible>
);

/** What the model was told about a build that failed. It can quote a log, so the person can look at it. */
const Sent = ({ failure }: { failure: Record<string, unknown> }) => (
  <Detail
    title={
      <>
        <ChevronRightIcon className="size-3.5 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
        What the model was told about the build
      </>
    }
  >
    {stringify(failure, { lineWidth: 0 })}
  </Detail>
);

const SIGNS = {
  added: { sign: "+", label: "Added", ink: "text-success-ink" },
  changed: { sign: "~", label: "Changed", ink: "text-warning-ink" },
  removed: { sign: "−", label: "Deleted", ink: "text-destructive-ink" },
};

/** What an answer did to the flow, with the way back. */
function Changes({
  edited: { changes, undone, blocked },
  onPick,
  onUndo,
}: {
  edited: Edited;
  onPick: Pick;
  onUndo: () => void;
}) {
  return (
    <div className="overflow-hidden rounded-lg border bg-card text-sm shadow-xs">
      <div className="flex h-10 items-center justify-between border-b px-3">
        <span className="font-bold">{undone ? "Undone" : plural(changes.length, "change")}</span>
        {!undone && (
          <ActionButton size="xs" variant="outline" blocked={blocked} onClick={onUndo}>
            <Undo2Icon /> Undo
          </ActionButton>
        )}
      </div>
      <ul className={`max-h-56 overflow-auto py-1 ${undone ? "line-through opacity-60" : ""}`}>
        {changes.map(({ name, kind, about }) => (
          <li key={name}>
            <button
              type="button"
              className="flex w-full items-baseline gap-2 px-3 py-0.5 text-left enabled:hover:bg-accent"
              disabled={undone || kind === "removed"}
              onClick={() => onPick(name)}
            >
              <span className={`w-2.5 shrink-0 font-mono font-bold ${SIGNS[kind].ink}`} title={SIGNS[kind].label}>
                {SIGNS[kind].sign}
              </span>
              <span className="truncate font-mono text-[0.8125rem]">{name}</span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{about}</span>
            </button>
          </li>
        ))}
      </ul>
      {!undone && <p className="border-t px-3 py-1.5 text-xs text-muted-foreground">On the canvas, not saved yet</p>}
    </div>
  );
}

/** A question, and all that was said and done after it. */
export function Answer({
  exchange: { question, parts, failure },
  edited,
  busy,
  graph,
  onPick,
  onUndo,
}: {
  exchange: Exchange;
  edited: Edited | undefined;
  busy: boolean;
  graph: FlowGraph;
  onPick: Pick;
  onUndo: () => void;
}) {
  const last = parts.at(-1);
  const writing = last?.type === "text" && last.state === "streaming";
  const working =
    last !== undefined && isToolUIPart(last) && !["output-available", "output-error"].includes(last.state);
  return (
    <article className="space-y-3">
      <p className="ml-8 rounded-lg border bg-secondary px-3 py-2 text-sm wrap-break-word whitespace-pre-wrap text-secondary-foreground">
        {question.split(/`([^`]+)`/).map((piece, index) =>
          // Every other piece stood in backticks, as the names after an `@` do.
          index % 2 ? (
            <code key={index} className="font-mono text-[0.8125rem] font-bold">
              {piece}
            </code>
          ) : (
            piece
          ),
        )}
      </p>
      {failure && <Sent failure={failure} />}
      {parts.map((part, index) =>
        part.type === "text" ? (
          <Prose key={index} text={part.text} graph={graph} onPick={onPick} />
        ) : isToolUIPart(part) ? (
          <ToolLine key={part.toolCallId} part={part} />
        ) : null,
      )}
      {busy && !writing && !working && (
        <div role="status" className="flex items-center gap-2 text-xs text-muted-foreground">
          <Spinner className="size-3.5" /> Thinking
        </div>
      )}
      {edited && !busy && <Changes edited={edited} onPick={onPick} onUndo={onUndo} />}
    </article>
  );
}
