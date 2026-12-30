import { t } from "@lingui/core/macro";
import { isToolUIPart, type UIMessage } from "ai";

import { count } from "@/shared/lib/format";

/** What the person looks at, which goes to the model in front of their words and is not shown. */
export type Sight = {
  branch: string;
  flow: string;
  selected: string[];
  problems: string[];
  /** Where somebody can go on who looks at `main`. */
  branches?: string[] | undefined;
  /** What is known about a run that failed, if the question is about one. */
  failure?: object | undefined;
  /** What came out when they tried an edit on the branch, if the model does not know it yet. */
  tried?: object | undefined;
  /** A question whose answer never came to an end, so the server does not know it. */
  unanswered?: string | undefined;
};

const OPEN = "<studio>";

const FAILED = "Failed build: ";
const TRIED = "Tried on the branch: ";
/** A log could hold the words that end the part of the Studio, so nothing in it opens or closes a tag. */
const quoted = (value: object) => JSON.stringify(value).replaceAll("<", String.raw`\u003c`);

export const sightWrite = ({ branch, flow, selected, problems, branches, failure, tried, unanswered }: Sight): string =>
  [
    OPEN,
    `Branch: ${branch}`,
    `Open flow: ${flow || "all flows"}`,
    ...(selected.length ? [`Selected: ${selected.join(", ")}`] : []),
    ...(problems.length ? [`Problems: ${problems.slice(0, 5).join("; ")}`] : []),
    ...(branches ? [`Branches that can be edited: ${branches.slice(0, 20).join(", ") || "none yet"}`] : []),
    ...(failure ? [`${FAILED}${quoted(failure)}`] : []),
    ...(tried ? [`${TRIED}${quoted(tried)}`] : []),
    ...(unanswered ? [`Before this, they asked the following and then stopped the answer: ${unanswered}`] : []),
    "</studio>",
  ].join("\n");

/** The words of a person, without what the Studio put in front of them. */
export const wordsOf = (message: UIMessage): string =>
  message.parts.flatMap((part) => (part.type === "text" && !part.text.startsWith(OPEN) ? [part.text] : [])).join("\n");

/** What the model got to know about a build, for the person who wants to see what was sent. */
function factsOf(message: UIMessage, kind: typeof FAILED | typeof TRIED): Record<string, unknown> | undefined {
  const sight = message.parts.find((part) => part.type === "text" && part.text.startsWith(OPEN));
  const line = sight?.type === "text" ? sight.text.split("\n").find((text) => text.startsWith(kind)) : undefined;
  return line ? (JSON.parse(line.slice(kind.length)) as Record<string, unknown>) : undefined;
}

/** The step that failed, or nothing for a run that failed before its first step. */
export function stepIn(failure: Record<string, unknown>): string {
  const step = failure.step as { step?: string } | undefined;
  return step?.step ?? "";
}

export type Exchange = {
  id: string;
  question: string;
  parts: UIMessage["parts"];
  /** What the model said that the answer took. Undefined before the first step has ended. */
  usage?: Usage | undefined;
  failure?: Record<string, unknown> | undefined;
  tried?: Record<string, unknown> | undefined;
};

/** Questions with all that was said and done after each. One answer can be several messages. */
export function exchangesOf(messages: UIMessage[]): Exchange[] {
  const exchanges: Exchange[] = [];
  for (const message of messages) {
    if (message.role === "user") {
      const [failure, tried] = [factsOf(message, FAILED), factsOf(message, TRIED)];
      const facts = { ...(failure && { failure }), ...(tried && { tried }) };
      exchanges.push({ id: message.id, question: wordsOf(message), parts: [], ...facts });
      continue;
    }
    const exchange = exchanges.at(-1);
    if (!exchange) continue;
    exchange.parts.push(...message.parts);
    // Each number of the server covers the steps before it, so the newest one is the whole answer.
    const { usage } = (message.metadata ?? {}) as { usage?: Usage };
    if (usage) exchange.usage = usage;
  }
  return exchanges;
}

/** Tokens, as the model counts them. `input` includes `cached`, and `unreported` are steps without a number. */
export type Usage = { input: number; output: number; cached: number; unreported: number };

/** What several answers took together. */
export const usageSum = (usages: (Usage | undefined)[]): Usage =>
  usages.reduce<Usage>(
    (sum, usage) => ({
      input: sum.input + (usage?.input ?? 0),
      output: sum.output + (usage?.output ?? 0),
      cached: sum.cached + (usage?.cached ?? 0),
      unreported: sum.unreported + (usage?.unreported ?? 0),
    }),
    { input: 0, output: 0, cached: 0, unreported: 0 },
  );

/** Tokens in words, or nothing for a model that does not say how many it took. */
export function usageText({ input, output, unreported }: Usage): string {
  if (!input && !output) return "";
  return unreported
    ? t`at least ${count(input)} tokens in, ${count(output)} out`
    : t`${count(input)} tokens in, ${count(output)} out`;
}

const settled = (state: string) => state === "output-available" || state === "output-error";

/** How many steps the model has taken for the last question. */
export const stepsOf = (message: UIMessage | undefined) =>
  message?.role === "assistant" ? message.parts.filter((part) => part.type === "step-start").length : 0;

/**
 * The end of the conversation, which is all that the server does not have yet: the results of the last tools, and the
 * new question.
 */
export function unsentOf(messages: UIMessage[]): UIMessage[] {
  return messages.slice(-2).map((message) => {
    if (message.role !== "assistant") return message;
    const last = message.parts.findLastIndex((part) => part.type === "step-start");
    return { ...message, parts: message.parts.slice(Math.max(last, 0)) };
  });
}

/** The conversation without the piece of an answer that broke off, so that it can be asked for again. */
export function brokenDrop(messages: UIMessage[]): UIMessage[] {
  const last = messages.at(-1);
  if (last?.role !== "assistant") return messages;
  const kept = last.parts.findLastIndex((part) => isToolUIPart(part) && settled(part.state));
  return kept < 0
    ? messages.slice(0, -1)
    : [...messages.slice(0, -1), { ...last, parts: last.parts.slice(0, kept + 1) }];
}
