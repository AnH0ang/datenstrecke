import { Chat, useChat } from "@ai-sdk/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { DefaultChatTransport, lastAssistantMessageIsCompleteWithToolCalls, type UIMessage } from "ai";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { type Files, useFlowDocument } from "@/entities/flow";
import {
  conversationDelete,
  conversationLatestOptions,
  csrfHeaders,
  errorText,
  isMissing,
  languageModelListOptions,
} from "@/shared/api";
import { useStored } from "@/shared/lib/storage";

import { type Change, changesOf } from "./changes";
import { brokenDrop, type Exchange, exchangesOf, sightWrite, stepsOf, unsentOf, wordsOf } from "./messages";
import { type Code, type Desk, TOOLS } from "./tools";

/** Steps of the model for one question, before somebody has to say that it may go on. */
const MOST_STEPS = 25;

/** What one answer did to the flow. */
type Turn = {
  before: Files;
  after: Files | null;
  /** Somebody edited the flow in between, so going back would lose that. */
  mixed: boolean;
  undone: boolean;
};
export type Edited = { changes: Change[]; undone: boolean; blocked: string | undefined };

/** What the callbacks of a chat share while it runs. */
const FRESH = () => ({
  turn: "",
  stopped: false,
  saved: true,
  limit: MOST_STEPS,
  queue: Promise.resolve(),
  /** Says no to an open question about code. */
  refuse: () => {},
});

type Looking = {
  /** The flow that is open, and the file that new nodes go to. */
  flow: string;
  file: string;
  selected: string[];
  problems: string[];
};

/** What went wrong, without the JSON that the server put around it. */
function problemOf(error: Error | undefined): string | undefined {
  if (!error) return undefined;
  try {
    return errorText(JSON.parse(error.message));
  } catch {
    return errorText(error);
  }
}

/** The conversation about the open project. It goes on while its pane is closed, and ends with the page. */
export function useAssistant({ open, flow, file, selected, problems }: Looking & { open: boolean }) {
  const { project, env, branch, path, allowed, locked } = useEnvironment();
  const client = useQueryClient();
  const denied = allowed("assistant:use");
  const [wanted, setWanted] = useStored(`assistant-model:${project}`, "");
  const [building, setBuilding] = useStored("assistant-builds", true);
  const [used, setUsed] = useState(false);
  const enabled = (open || used) && !denied;

  const listed = useQuery({ ...languageModelListOptions({ path }), enabled });
  const models = listed.data?.language_models ?? [];
  const model = models.find((item) => item.name === wanted) ?? models[0];
  // It is read once. From then on, this page knows more than the server.
  const latest = conversationLatestOptions({ path });
  const known = useQuery({
    ...latest,
    enabled: enabled && model !== undefined,
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  useEffect(() => () => client.removeQueries({ queryKey: latest.queryKey }), [client, project]); // oxlint-disable-line react/exhaustive-deps

  const [turns, setTurns] = useState<Record<string, Turn>>({});
  const [running, setRunning] = useState(0);
  const [asked, setAsked] = useState<{ codes: Code[]; answer: (allowed: boolean) => void } | null>(null);
  const [limit, setLimit] = useState(MOST_STEPS);
  const files = useFlowDocument((state) => state.files);

  // What the callbacks of the chat need as it is when they run, and not as it was when the chat began.
  const now = useRef(FRESH());
  const desk: Desk = {
    project,
    env,
    branch,
    flow: file,
    seesRows: model?.sees_rows ?? false,
    client,
    edit: (change) => {
      const document = useFlowDocument.getState();
      const id = now.current.turn;
      document.edit(change);
      const after = useFlowDocument.getState().files;
      setTurns((all) => {
        const turn = all[id];
        if (!turn) return all;
        const mixed = turn.mixed || document.files !== (turn.after ?? turn.before);
        return { ...all, [id]: { ...turn, after, mixed } };
      });
    },
    allow: (codes) =>
      new Promise((resolve) => {
        const answer = (allowed: boolean) => {
          setAsked(null);
          resolve(allowed);
        };
        now.current.refuse = () => answer(false);
        setAsked({ codes, answer });
      }),
  };
  const live = useRef({ desk, model: "", editing: false });
  live.current = { desk, model: model?.name ?? "", editing: building && !locked };

  const chat = useMemo(() => {
    const made: Chat<UIMessage> = new Chat({
      id: known.data?.id ?? crypto.randomUUID(),
      messages: (known.data?.messages ?? []) as unknown as UIMessage[],
      transport: new DefaultChatTransport({
        prepareSendMessagesRequest: ({ id, messages }) => ({
          api: `/api/v1/projects/${project}/conversations/${id}/answers`,
          credentials: "include",
          headers: csrfHeaders(),
          body: {
            language_model: live.current.model,
            editing: live.current.editing,
            messages: unsentOf(messages),
          },
        }),
      }),
      sendAutomaticallyWhen: ({ messages }) =>
        !now.current.stopped &&
        stepsOf(messages.at(-1)) < now.current.limit &&
        lastAssistantMessageIsCompleteWithToolCalls({ messages }),
      onData: ({ type }) => {
        if (type === "data-conversation-saved") now.current.saved = true;
      },
      onToolCall: ({ toolCall: { toolName, toolCallId, input } }) => {
        const tool = TOOLS[toolName];
        // The server answers the others itself.
        if (!tool) return;
        setRunning((count) => count + 1);
        // One after the other, because each edit starts from the one before.
        now.current.queue = now.current.queue.then(async () => {
          try {
            if (now.current.stopped) throw new Error("The person stopped this");
            const output = await tool.run(tool.input.parse(input), live.current.desk);
            void made.addToolOutput({ tool: toolName, toolCallId, output });
          } catch (error) {
            void made.addToolOutput({ state: "output-error", tool: toolName, toolCallId, errorText: errorText(error) });
          } finally {
            setRunning((count) => count - 1);
          }
        });
      },
    });
    return made;
  }, [known.data, project]);
  const { messages, status, error, setMessages } = useChat({ chat, throttle: 50 });
  // The page takes the unsaved flow along, so an answer that goes on would have nothing to work on.
  useEffect(() => () => void chat.stop(), [chat]);

  const busy = status === "submitted" || status === "streaming" || running > 0;
  const capped =
    !busy && !error && stepsOf(messages.at(-1)) >= limit && lastAssistantMessageIsCompleteWithToolCalls({ messages });

  const begin = () => {
    now.current = { ...now.current, stopped: false, saved: false };
  };
  const send = (text: string) => {
    const unanswered = now.current.saved
      ? undefined
      : wordsOf(messages.findLast((item) => item.role === "user") ?? { id: "", role: "user", parts: [] });
    const id = crypto.randomUUID();
    begin();
    now.current.turn = id;
    now.current.limit = MOST_STEPS;
    setLimit(MOST_STEPS);
    setUsed(true);
    setTurns((all) => ({ ...all, [id]: { before: files, after: null, mixed: false, undone: false } }));
    void chat.sendMessage({
      id,
      role: "user",
      parts: [
        { type: "text", text: sightWrite({ branch, flow, selected, problems, unanswered }) },
        { type: "text", text },
      ],
    });
  };
  /** Ask the server again for what broke off, with the results of the tools so far. */
  const retry = () => {
    setMessages(brokenDrop(messages));
    begin();
    void chat.sendMessage();
  };
  const goOn = () => {
    now.current.limit += MOST_STEPS;
    setLimit(now.current.limit);
    begin();
    void chat.sendMessage();
  };
  const stop = () => {
    now.current.stopped = true;
    now.current.refuse();
    void chat.stop();
  };
  /** Forget the conversation, here at once and then on the server. */
  const reset = () => {
    stop();
    const old = messages.length ? chat.id : undefined;
    now.current = FRESH();
    setTurns({});
    client.setQueryData(latest.queryKey, { id: null, messages: [] });
    if (!old) return;
    conversationDelete({ path: { project, conversation: old }, throwOnError: true }).catch((failure: unknown) => {
      // The server never got to know a conversation whose first answer broke off.
      if (!isMissing(failure)) toast.error("The old chat could not be deleted", { description: errorText(failure) });
    });
  };

  const editedBy = useMemo(() => {
    const found: Record<string, Edited> = {};
    for (const [id, turn] of Object.entries(turns)) {
      const changes = turn.after ? changesOf(turn.before, turn.after) : [];
      if (!changes.length) continue;
      const blocked = turn.mixed
        ? "You edited the flow at the same time. Use undo on the canvas"
        : turn.after === files
          ? locked
          : "The flow was edited or saved after this. Use undo on the canvas";
      // Undo on the canvas can bring back what was undone here.
      found[id] = { changes, undone: turn.undone && turn.after !== files, blocked };
    }
    return found;
  }, [turns, files, locked]);
  const undo = (id: string) => {
    const turn = turns[id];
    if (!turn) return;
    useFlowDocument.getState().edit(() => turn.before);
    setTurns((all) => ({ ...all, [id]: { ...turn, undone: true } }));
  };

  const exchanges: Exchange[] = useMemo(() => exchangesOf(messages), [messages]);
  const last = editedBy[exchanges.at(-1)?.id ?? ""];
  return {
    denied,
    loading: enabled && (listed.isPending || (model !== undefined && known.isPending)),
    failure: listed.error ?? known.error,
    models,
    model,
    setModel: setWanted,
    building: building && !locked,
    setBuilding,
    locked,
    exchanges,
    editedBy,
    /** The nodes that the last answer added or changed, for a mark on the canvas. */
    touched: useMemo(
      () =>
        last && !last.undone ? last.changes.filter((item) => item.kind !== "removed").map((item) => item.name) : [],
      [last],
    ),
    busy,
    asked,
    capped,
    problem: problemOf(error),
    send,
    stop,
    retry,
    goOn,
    reset,
    undo,
  };
}

export type Assistant = ReturnType<typeof useAssistant>;
