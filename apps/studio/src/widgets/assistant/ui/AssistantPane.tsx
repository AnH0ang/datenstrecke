import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";
import { ArrowDownIcon, HistoryIcon, PlugIcon, RotateCcwIcon, SparklesIcon, SquarePenIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import type { FlowGraph } from "@/entities/flow";
import type { LanguageModel } from "@/shared/api";
import { EmptyState, ErrorState, IconButton, Loading } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { stepIn, usageSum } from "../model/messages";
import { tryKey } from "../model/tries";
import type { Assistant } from "../model/use-assistant";
import { Answer } from "./Answer";
import { ChatList } from "./ChatList";
import { CheckDrafts } from "./CheckDrafts";
import { Composer } from "./Composer";
import { FixOnBranch } from "./FixOnBranch";
import { Review } from "./Review";
import { Rules } from "./Rules";
import { TestDrafts } from "./TestDrafts";

/** Where questions go: a host, or the name of a provider that the installation chose. */
const hostOf = ({ config }: LanguageModel) =>
  config.base_url && URL.canParse(config.base_url)
    ? new URL(config.base_url).host
    : config.provider || "api.anthropic.com";

/** First questions that fit what is open. */
function ideasOf(graph: FlowGraph, selected: string[], building: boolean, failed: boolean): string[] {
  const [node] = selected;
  const data = graph.nodes.find((item) => item.role === "dataset" && !item.writer);
  if (!graph.nodes.length) return building ? [t`Which files and tables can I start from?`] : [];
  return [
    ...(failed ? [t`Why did the last build fail?`] : []),
    node ? t`Explain what ${node} does` : t`Explain this flow`,
    ...(building && data ? [t`Clean up ${node ?? data.name}`, t`Add checks to ${node ?? data.name}`] : []),
    t`What could go wrong in this flow?`,
  ];
}

/** The chat beside the canvas. */
export function AssistantPane({
  assistant,
  graph,
  selected,
  failed,
  onPick,
}: {
  assistant: Assistant;
  graph: FlowGraph;
  selected: string[];
  /** Whether the last build of this branch failed. */
  failed: boolean;
  /** Select a node on the canvas. */
  onPick: (name: string) => void;
}) {
  const { project, env, allowed } = useEnvironment();
  const { model, exchanges, busy } = assistant;
  const scroller = useRef<HTMLDivElement>(null);
  const [following, setFollowing] = useState(true);
  // New text pulls the view down, as long as nobody has scrolled up to read.
  useEffect(() => {
    if (following) scroller.current?.scrollTo({ top: scroller.current.scrollHeight });
  }, [exchanges, busy, following, assistant.asked]);
  // The answer whose edit is on the canvas now. An older one is part of the flow that this one started from.
  const newest = exchanges.findLastIndex(({ id }, index) => {
    const edited = assistant.editedBy[id];
    return assistant.tries[index] !== undefined || (edited !== undefined && !edited.undone);
  });
  // The step whose failure was explained last. On main, somebody has to go to a branch to fix it.
  const failure = exchanges.findLast((item) => item.failure)?.failure;

  if (assistant.failure) return <ErrorState error={assistant.failure} className="h-full" />;
  if (assistant.loading) {
    return (
      <div className="p-4">
        <Loading rows={3} />
      </div>
    );
  }
  if (!model) {
    const blocked = allowed("connection:write");
    return (
      <EmptyState
        icon={SparklesIcon}
        title={t`Build with a language model`}
        className="h-full"
        action={
          !blocked && (
            <Button size="sm" asChild>
              <Link to="/projects/$project/settings/assistant" params={{ project }} search={{ env }}>
                <PlugIcon /> <Trans>Connect a model</Trans>
              </Link>
            </Button>
          )
        }
      >
        {blocked
          ? t`It explains the flow and changes it for you. Somebody who manages the connections of this project has to connect a model first.`
          : t`It explains the flow and changes it for you. Connect the model that you want to use, also one on your own server.`}
      </EmptyState>
    );
  }
  if (assistant.listing) return <ChatList assistant={assistant} />;
  return (
    <section className="flex h-full min-h-0 flex-col" aria-label={t`Assistant`}>
      <div
        ref={scroller}
        className="relative min-h-0 flex-1 space-y-5 overflow-auto p-4"
        onScroll={({ currentTarget: { scrollHeight, scrollTop, clientHeight } }) =>
          setFollowing(scrollHeight - scrollTop - clientHeight < 40)
        }
        tabIndex={0}
      >
        {exchanges.length === 0 && (
          <div className="space-y-4">
            <p className="text-sm">
              <Trans>
                Describe what the flow should do. Changes appear on the canvas, unsaved, and you can undo them.
              </Trans>
            </p>
            <div className="flex flex-col items-start gap-2">
              {ideasOf(graph, selected, assistant.building, failed).map((idea) => (
                <Button
                  key={idea}
                  size="sm"
                  variant="outline"
                  className="h-auto min-h-8 py-1 text-left whitespace-normal"
                  onClick={() => assistant.send(idea)}
                >
                  {idea}
                </Button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              <Trans>
                Your messages and the names, columns and settings of this flow go to{" "}
                <span className="font-mono">{hostOf(model)}</span>.
              </Trans>{" "}
              {model.sees_rows ? t`Rows can be sent as well.` : t`Rows and values are not sent.`}
            </p>
          </div>
        )}
        {exchanges.map((exchange, index) => (
          <Answer
            key={exchange.id}
            exchange={exchange}
            whole={
              index > 0 && index === exchanges.length - 1 ? usageSum(exchanges.map((item) => item.usage)) : undefined
            }
            edited={assistant.editedBy[exchange.id]}
            tried={assistant.tries[index]}
            tryId={tryKey(assistant.id, index)}
            trying={index === newest && assistant.isHere(index) ? assistant.trying : undefined}
            unsaved={assistant.trying.dirty}
            busy={busy && index === exchanges.length - 1}
            graph={graph}
            onPick={onPick}
            onUndo={() => assistant.undo(exchange.id)}
            onTry={() => assistant.tryIt(index)}
          />
        ))}
        {assistant.asked && (
          <div role="alert" className="space-y-2 rounded-lg border bg-card p-3 text-sm shadow-xs">
            <p className="font-bold">
              <Trans>Run this Python code?</Trans>
            </p>
            <p className="text-muted-foreground">
              <Trans>
                It runs on a worker with every check and preview from now on, with your permissions. Read it first.
              </Trans>
            </p>
            {assistant.asked.codes.map(({ name, code }) => (
              <div key={name}>
                <p className="font-mono text-[0.8125rem] font-bold">{name}</p>
                <pre className="max-h-64 overflow-auto rounded-md border bg-secondary-background p-2 font-mono text-xs">
                  {code}
                </pre>
              </div>
            ))}
            <div className="flex gap-2">
              <Button size="xs" onClick={() => assistant.asked?.answer(true)}>
                <Trans>Allow</Trans>
              </Button>
              <Button size="xs" variant="outline" onClick={() => assistant.asked?.answer(false)}>
                <Trans>Don't allow</Trans>
              </Button>
            </div>
          </div>
        )}
        {assistant.reviewed?.kind === "descriptions" && (
          <Review
            proposals={assistant.reviewed.items}
            graph={graph}
            onPick={onPick}
            onAnswer={assistant.reviewed.answer}
          />
        )}
        {assistant.reviewed?.kind === "checks" && (
          <CheckDrafts drafts={assistant.reviewed.items} onAnswer={assistant.reviewed.answer} />
        )}
        {assistant.reviewed?.kind === "tests" && (
          <TestDrafts
            drafts={assistant.reviewed.items}
            seesRows={model.sees_rows}
            unsaved={assistant.trying.dirty}
            onAnswer={assistant.reviewed.answer}
          />
        )}
        {failure && assistant.branches && !busy && !assistant.problem && (
          <FixOnBranch step={stepIn(failure)} branches={assistant.branches} />
        )}
        {assistant.problem && !busy && (
          <div role="alert" className="space-y-2 rounded-lg border bg-card p-3 text-sm shadow-xs">
            <p className="wrap-break-word text-destructive-ink">{assistant.problem}</p>
            <Button size="xs" variant="outline" onClick={assistant.retry}>
              <RotateCcwIcon /> <Trans>Try again</Trans>
            </Button>
          </div>
        )}
        {assistant.capped && (
          <div className="flex items-center justify-between gap-3 rounded-lg border bg-card p-3 text-sm shadow-xs">
            <Trans>
              It took many steps and is not done yet.
              <Button size="xs" onClick={assistant.goOn}>
                Go on
              </Button>
            </Trans>
          </div>
        )}
      </div>
      {!following && !assistant.reviewed && (
        <div className="relative">
          <Button
            size="xs"
            variant="outline"
            className="absolute bottom-2 left-1/2 -translate-x-1/2"
            onClick={() => setFollowing(true)}
          >
            <ArrowDownIcon /> <Trans>Newest</Trans>
          </Button>
        </div>
      )}
      <Composer assistant={assistant} graph={graph} selected={selected}>
        <Rules start={exchanges.length === 0} />
      </Composer>
    </section>
  );
}

/** Beside the tabs of the pane. */
export const AssistantActions = ({ assistant }: { assistant: Assistant }) =>
  assistant.model && (
    <>
      <IconButton
        label={assistant.listing ? t`Back to the chat` : t`Chats`}
        variant={assistant.listing ? "default" : "ghost"}
        onClick={() => assistant.setListing(!assistant.listing)}
      >
        <HistoryIcon />
      </IconButton>
      <IconButton
        label={t`New chat`}
        disabled={!assistant.exchanges.length || assistant.busy}
        onClick={assistant.begin}
      >
        <SquarePenIcon />
      </IconButton>
    </>
  );
