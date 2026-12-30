import { Chat, useChat } from "@ai-sdk/react";
import { t } from "@lingui/core/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DefaultChatTransport, lastAssistantMessageIsCompleteWithToolCalls, type UIMessage } from "ai";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { branchOf, useEnvironment } from "@/entities/environment";
import { changedFiles, checkOptions, type Files, overridesOf, useFlowDocument } from "@/entities/flow";
import { flowMerge } from "@/features/file-save";
import { type Handover, useHandover } from "@/features/run-explain";
import {
  branchListOptions,
  conversationDelete,
  conversationGet,
  conversationLatestOptions,
  conversationListQueryKey,
  csrfHeaders,
  errorText,
} from "@/shared/api";
import { useStored } from "@/shared/lib/storage";

import { type Change, changesOf } from "./changes";
import type { Code, Desk, Drafts } from "./desk";
import { brokenDrop, type Exchange, exchangesOf, sightWrite, stepsOf, unsentOf, wordsOf } from "./messages";
import { proofFacts } from "./proof";
import { checkFacts, cleanerAt, type Failure, failureRead, shownAs } from "./runs";
import { toolRun, TOOLS } from "./tools";
import { type Try, tryKey, tryStart, unsavedIn, useTries } from "./tries";
import { useLanguageModel } from "./use-language-model";
import { useProof } from "./use-proof";

/** Steps of the model for one question, before somebody has to say that it may go on. */
const MOST_STEPS = 25;

/** What one answer did to the flow. */
type Turn = {
  env: string;
  before: Files;
  after: Files | null;
  /** Somebody edited the flow in between, so going back would lose that. */
  mixed: boolean;
  undone: boolean;
};
export type Edited = { changes: Change[]; undone: boolean; blocked: string | undefined };

/** What the model proposes and nobody has answered yet. */
export type Reviewed = {
  [Kind in keyof Drafts]: { kind: Kind; items: Drafts[Kind][]; answer: (taken: Drafts[Kind][]) => void };
}[keyof Drafts];

/** A conversation that this page has open or had open, and what its callbacks share while it runs. */
type Talk = {
  chat: Chat<UIMessage>;
  turn: string;
  stopped: boolean;
  saved: boolean;
  limit: number;
  queue: Promise<void>;
  /** Says no to an open question, such as the one about code. */
  refuse: () => void;
};
type Sending = {
  talk?: Talk;
  failure?: Failure | undefined;
  /** Lets the assistant change the flow, because the question asks for exactly that. */
  build?: boolean;
};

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

/** The conversations about the open project. One goes on while its pane is closed, and stops with the page. */
export function useAssistant({ open, flow, file, selected, problems }: Looking & { open: boolean }) {
  const { project, env, branch, isMain, path, allowed, locked } = useEnvironment();
  const client = useQueryClient();
  const denied = allowed("assistant:use");
  const [building, setBuilding] = useStored("assistant-builds", true);
  const [used, setUsed] = useState(false);
  const enabled = (open || used) && !denied;

  const { listed, models, model, setWanted } = useLanguageModel(enabled);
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
  // Nobody can edit `main`, so the assistant has to know where somebody can go on.
  const { data: branched } = useQuery({ ...branchListOptions({ path }), enabled: enabled && isMain });
  const branches = isMain ? branched?.branches.flatMap((item) => (item.protected ? [] : [item.name])) : undefined;

  const [turns, setTurns] = useState<Record<string, Turn>>({});
  const [running, setRunning] = useState(0);
  const [asked, setAsked] = useState<{ codes: Code[]; answer: (allowed: boolean) => void } | null>(null);
  const [reviewed, setReviewed] = useState<Reviewed | null>(null);
  const [listing, setListing] = useState(false);
  const files = useFlowDocument((state) => state.files);
  const base = useFlowDocument((state) => state.base);

  const [talks] = useState(() => new Map<string, Talk>());
  const [first] = useState(() => crypto.randomUUID());
  /** The conversation that somebody chose or began. Until then, it is the last one. */
  const [picked, setPicked] = useState<string | null>(null);

  // What the callbacks of the chat need as it is when they run, and not as it was when the chat began.
  const deskOf = (talk: Talk): Desk => ({
    project,
    env,
    branch,
    open: flow,
    flow: file,
    seesRows: (model?.sees_rows ?? false) && !allowed("dataset:preview"),
    editing: live.current.editing,
    client,
    edit: (change) => {
      const document = useFlowDocument.getState();
      const id = talk.turn;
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
        talk.refuse = () => answer(false);
        setAsked({ codes, answer });
      }),
    review: <Kind extends keyof Drafts>(kind: Kind, items: Drafts[Kind][]) =>
      new Promise<Drafts[Kind][]>((resolve) => {
        const answer = (taken: Drafts[Kind][]) => {
          setReviewed(null);
          resolve(taken);
        };
        talk.refuse = () => answer([]);
        setReviewed({ kind, items, answer } as unknown as Reviewed);
      }),
  });
  const live = useRef({ deskOf, model: "", editing: false, branch });
  live.current = { deskOf, model: model?.name ?? "", editing: building && !locked, branch };

  /** A conversation of this page, which is made when it is not there yet. */
  const talkOf = (id: string, messages: UIMessage[] = []): Talk => {
    const found = talks.get(id);
    if (found) return found;
    const chat: Chat<UIMessage> = new Chat({
      id,
      messages,
      transport: new DefaultChatTransport({
        prepareSendMessagesRequest: ({ messages: all }) => ({
          api: `/api/v1/projects/${project}/conversations/${id}/answers`,
          credentials: "include",
          headers: csrfHeaders(),
          body: {
            language_model: live.current.model,
            editing: live.current.editing,
            branch: live.current.branch,
            messages: unsentOf(all),
          },
        }),
      }),
      sendAutomaticallyWhen: ({ messages: all }) =>
        !talk.stopped &&
        stepsOf(all.at(-1)) < talk.limit &&
        lastAssistantMessageIsCompleteWithToolCalls({ messages: all }),
      onData: ({ type }) => {
        if (type !== "data-conversation-saved") return;
        talk.saved = true;
        void client.invalidateQueries({ queryKey: conversationListQueryKey({ path: { project } }) });
      },
      onToolCall: ({ toolCall: { toolName, toolCallId, input } }) => {
        // The server answers the others itself.
        if (!TOOLS[toolName]) return;
        setRunning((count) => count + 1);
        // One after the other, because each edit starts from the one before.
        talk.queue = talk.queue.then(async () => {
          try {
            if (talk.stopped) throw new Error("The person stopped this");
            const output = await toolRun(toolName, input, live.current.deskOf(talk));
            void chat.addToolOutput({ tool: toolName, toolCallId, output });
          } catch (error) {
            void chat.addToolOutput({ state: "output-error", tool: toolName, toolCallId, errorText: errorText(error) });
          } finally {
            setRunning((count) => count - 1);
          }
        });
      },
    });
    const talk: Talk = {
      chat,
      turn: "",
      stopped: false,
      saved: true,
      limit: MOST_STEPS,
      queue: Promise.resolve(),
      refuse: () => {},
    };
    talks.set(id, talk);
    return talk;
  };
  const talk = picked
    ? talkOf(picked)
    : talkOf(known.data?.id ?? first, (known.data?.messages ?? []) as unknown as UIMessage[]);
  const { chat } = talk;
  const { messages, status, error, setMessages } = useChat({ chat, throttle: 50 });
  // The page takes the unsaved flow along, so an answer that goes on would have nothing to work on.
  useEffect(() => () => void chat.stop(), [chat]);

  const commit = useFlowDocument((state) => state.commit);
  const unsaved = useMemo(() => unsavedIn(base, files), [base, files]);
  const dirty = changedFiles(base, files).length > 0;
  const busy = status === "submitted" || status === "streaming" || running > 0;
  const capped =
    !busy &&
    !error &&
    stepsOf(messages.at(-1)) >= talk.limit &&
    lastAssistantMessageIsCompleteWithToolCalls({ messages });

  const exchanges: Exchange[] = useMemo(() => exchangesOf(messages), [messages]);
  // Everything that somebody tried in this conversation, by the place of the question.
  const kept = useTries((state) => state.tries);
  const tries: (Try | undefined)[] = exchanges.map((_, place) => kept[tryKey(chat.id, place)]);
  const newest = tries.findLastIndex(Boolean);
  const newestKey = tryKey(chat.id, newest);
  const { proof } = useProof(newestKey, enabled ? tries[newest] : undefined);
  /** What came out of the last try, if the model has not read it. It is told no value that it may not see. */
  const triedRead = async (): Promise<object | undefined> => {
    const tried = tries[newest];
    if (!tried || tried.told || !proof) return undefined;
    const desk = deskOf(talk);
    const clean = await cleanerAt(desk, tried.commit);
    if (tried.proof) useTries.getState().change(newestKey, { told: true });
    const facts = proofFacts(proof, clean, (check) => checkFacts(check, clean));
    return { branch: branchOf(tried.env), run: tried.run, edited_since: tried.commit !== commit || dirty, ...facts };
  };

  const send = async (text: string, { talk: to = talk, failure, build = false }: Sending = {}) => {
    if (!trying.isPending) trying.reset();
    // Without it, the answer only knows less.
    const tried = to === talk ? await triedRead().catch(() => undefined) : undefined;
    const last = to.chat.messages.findLast((item) => item.role === "user");
    const unanswered = to.saved || !last ? undefined : wordsOf(last);
    const id = crypto.randomUUID();
    if (build) {
      setBuilding(true);
      live.current = { ...live.current, editing: !locked };
    }
    Object.assign(to, { turn: id, stopped: false, saved: false, limit: MOST_STEPS });
    setUsed(true);
    setListing(false);
    setTurns((all) => ({ ...all, [id]: { env, before: files, after: null, mixed: false, undone: false } }));
    await to.chat.sendMessage({
      id,
      role: "user",
      parts: [
        {
          type: "text",
          text: sightWrite({ branch, flow, selected, problems, branches, failure, tried, unanswered }),
        },
        { type: "text", text },
      ],
    });
  };
  /** Ask the server again for what broke off, with the results of the tools so far. */
  const retry = () => {
    setMessages(brokenDrop(messages));
    Object.assign(talk, { stopped: false, saved: false });
    void chat.sendMessage();
  };
  const goOn = () => {
    Object.assign(talk, { stopped: false, saved: false, limit: talk.limit + MOST_STEPS });
    void chat.sendMessage();
  };
  const stop = () => {
    talk.stopped = true;
    talk.refuse();
    void chat.stop();
  };
  /** Begins another conversation. The one before stays in the list. */
  const begin = (): Talk => {
    const id = crypto.randomUUID();
    setPicked(id);
    setListing(false);
    return talkOf(id);
  };
  const opening = useMutation({
    mutationFn: async (id: string) => {
      // What this page knows of a conversation is newer than what the server has.
      if (talks.has(id)) return id;
      const { data } = await conversationGet({ path: { project, conversation: id }, throwOnError: true });
      talkOf(id, data.messages as unknown as UIMessage[]);
      return id;
    },
    onSuccess: (id) => {
      setPicked(id);
      setListing(false);
    },
    onError: (failure) => toast.error(t`The chat could not be opened`, { description: errorText(failure) }),
  });
  const removing = useMutation({
    mutationFn: (id: string) => conversationDelete({ path: { project, conversation: id }, throwOnError: true }),
    onSuccess: (_, id) => {
      if (id === chat.id) setPicked(crypto.randomUUID());
      talks.delete(id);
      void client.invalidateQueries({ queryKey: conversationListQueryKey({ path }) });
    },
    onError: (failure) => toast.error(t`The chat could not be deleted`, { description: errorText(failure) }),
  });

  /** Reads everything about a failed step, and asks for the cause in a conversation of its own. */
  const explain = useMutation({
    mutationFn: async ({ run, step }: { run: string; step: string }) => {
      const { base, files: open } = useFlowDocument.getState();
      // The names of columns are no values, also where only the check knows them.
      const check = await client
        .fetchQuery(checkOptions({ path, query: { env } }, overridesOf(base, open)))
        .catch(() => null);
      const columns = Object.values(check?.schemas ?? {}).flatMap(Object.keys);
      const failure = await failureRead(deskOf(talk), { run, step }, columns);
      return { run, step, failure };
    },
    onSuccess: ({ run, step, failure }) => {
      const subject = step ? t`\`${step}\` failed in run ${shownAs(run)}` : t`Run ${shownAs(run)} could not be planned`;
      const wish = live.current.editing ? t`Fix it in the flow if you can.` : t`What would fix it?`;
      void send(t`${subject}. What is the cause? ${wish}`, { talk: begin(), failure });
    },
    onError: (failure) => toast.error(t`The run could not be read`, { description: errorText(failure) }),
  });
  const loading = enabled && (listed.isPending || (model !== undefined && known.isPending));
  const { waiting, taken } = useHandover();
  const handed = waiting?.project === project && waiting.env === env ? waiting : null;
  const receive = useRef<(handover: Handover) => void>(() => {});
  receive.current = (handover) => {
    taken();
    // Without a model, the pane says how to connect one.
    if (!model) return;
    if ("run" in handover) explain.mutate(handover);
    else void send(handover.text, { talk: handover.goesOn ? talk : begin(), build: true });
  };
  // An answer that is still being written comes to its end first.
  useEffect(() => {
    if (handed && enabled && !loading && !busy) receive.current(handed);
  }, [handed, enabled, loading, busy]);

  const editedBy = useMemo(() => {
    const found: Record<string, Edited> = {};
    for (const [id, turn] of Object.entries(turns)) {
      const changes = turn.after ? changesOf(turn.before, turn.after) : [];
      if (!changes.length) continue;
      const blocked = turn.mixed
        ? t`You edited the flow at the same time. Use undo on the canvas`
        : turn.after === files
          ? locked
          : t`The flow was edited or saved after this. Use undo on the canvas`;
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

  const trying = useMutation({
    mutationFn: ({ key, before }: { env: string; key: string; before: Files | undefined }) =>
      tryStart({ client, project, env, branch }, key, before),
  });
  const merging = useMutation({
    mutationFn: () => flowMerge({ client, project, branch }),
    onSuccess: (conflict) => {
      trying.reset();
      if (conflict) toast.warning(t`Both sides changed the same lines. Resolve the marked places in the YAML view`);
      else toast.success(t`Merged with the newer version. Nothing is saved yet, so look at it and try it again`);
    },
    onError: (failure) => toast.error(errorText(failure)),
  });
  const last = editedBy[exchanges.at(-1)?.id ?? ""];
  return {
    denied,
    loading: loading || opening.isPending || explain.isPending,
    failure: listed.error ?? known.error,
    models,
    model,
    setModel: setWanted,
    building: building && !locked,
    /** Branches to go on with, while `main` is open. */
    branches,
    setBuilding,
    locked,
    exchanges,
    editedBy,
    /** Saves the edits of the person who clicks and builds them, once for each click. */
    tries,
    tryIt: (place: number) =>
      trying.mutate({ env, key: tryKey(chat.id, place), before: turns[exchanges[place]?.id ?? ""]?.before }),
    /** Whether an answer worked on the branch that is open. One about another branch is no edit here. */
    isHere: (place: number) => (turns[exchanges[place]?.id ?? ""]?.env ?? tries[place]?.env) === env,
    trying: {
      pending: trying.isPending,
      error: trying.variables?.env === env ? trying.error : null,
      blocked: locked ?? allowed("flow:run") ?? allowed("connection:use") ?? allowed("run:read"),
      unsaved,
      dirty,
      merge: () => merging.mutate(),
      merging: merging.isPending,
    },
    /** The nodes that the last answer added or changed, for a mark on the canvas. */
    touched: useMemo(
      () =>
        last && !last.undone ? last.changes.filter((item) => item.kind !== "removed").map((item) => item.name) : [],
      [last],
    ),
    busy,
    asked,
    reviewed,
    capped,
    problem: problemOf(error),
    send: (text: string) => void send(text),
    stop,
    retry,
    goOn,
    undo,
    /** The conversation that is open, and the list of all. */
    id: chat.id,
    begin: () => void begin(),
    listing,
    setListing,
    open: opening.mutate,
    remove: removing.mutate,
  };
}

export type Assistant = ReturnType<typeof useAssistant>;
