/** What "Try it on this branch" does: it saves the edits, builds what they change, and remembers the build. */
import { t } from "@lingui/core/macro";
import type { QueryClient } from "@tanstack/react-query";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

import {
  changedFiles,
  type Files,
  type FlowNode,
  graphDerive,
  isTraining,
  MANIFEST,
  useFlowDocument,
} from "@/entities/flow";
import { flowSave } from "@/features/file-save";
import { runCreate, runListQueryKey } from "@/shared/api";

import { changesOf } from "./changes";
import type { Proof } from "./proof";

export type Try = {
  /** Empty for one from before it was kept. */
  project?: string;
  env: string;
  commit: string;
  /** The build. Empty when nothing was left to build. */
  run: string;
  /** The datasets and transforms that the edits changed. */
  nodes: string[];
  /** What came out, once nothing about it changes any more. */
  proof?: Proof;
  /** The model has read it. */
  told?: boolean;
};

type State = {
  /** By conversation and question. The oldest come first. */
  tries: Record<string, Try>;
  put: (key: string, next: Try) => void;
  change: (key: string, values: Partial<Try>) => void;
};

const MOST = 20;

/** They last as long as the browser tab, also when somebody looks at another page while the build runs. */
export const useTries = create<State>()(
  persist(
    (set) => ({
      tries: {},
      put: (key, next) =>
        set(({ tries: { [key]: _, ...others } }) => ({
          tries: Object.fromEntries([...Object.entries(others), [key, next] as const].slice(-MOST)),
        })),
      change: (key, values) =>
        set(({ tries }) => (tries[key] ? { tries: { ...tries, [key]: { ...tries[key], ...values } } } : {})),
    }),
    { name: "assistant-tries", storage: createJSONStorage(() => sessionStorage) },
  ),
);

/** Conversations know their questions by other ids after a reload, so a question is known by its place. */
export const tryKey = (conversation: string, place: number) => `${conversation}/${place}`;

const contentOf = (base: Record<string, { content: string }>): Files =>
  Object.fromEntries(Object.entries(base).map(([path, { content }]) => [path, content]));

/** What is not saved yet: all of it goes along when somebody tries the flow. */
export const unsavedIn = (base: Record<string, { hash: string | null; content: string }>, files: Files) =>
  changedFiles(base, files).length ? changesOf(contentOf(base), files).map((change) => change.name) : [];

/** The nodes that a build has to look at again after an edit. Of what was deleted, its readers have changed as well. */
export function nodesTouched(before: Files, after: Files): string[] {
  const now = graphDerive(after);
  const changed = changesOf(before, after).map((change) => change.name);
  // Another value for a parameter changes whatever names one. A model that learns only on request still waits for it.
  const params =
    before[MANIFEST] === after[MANIFEST] ? [] : now.nodes.filter((node) => hasParams(node) && !waits(node));
  return [...new Set([...changed, ...params.map((node) => node.name)])].filter((name) => now.byName[name]);
}

const hasParams = ({ value }: FlowNode) => JSON.stringify(value).includes("${params.");
const waits = ({ type, value }: FlowNode) => isTraining(type) && value.rebuild !== "auto";

/**
 * Saves the edits on the branch and builds them, with what comes from them. It is only called when a person clicks, and
 * that click counts for this one save and this one build.
 */
export async function tryStart(
  { client, project, env, branch }: { client: QueryClient; project: string; env: string; branch: string },
  key: string,
  /** The flow before the answer, which somebody may have saved since. */
  before: Files | undefined,
): Promise<Try> {
  if (branch === "main") throw new Error(t`Nothing is tried on main. Switch to a branch`);
  const { base, files } = useFlowDocument.getState();
  const saved = contentOf(base);
  const nodes = [...new Set([before ?? saved, saved].flatMap((older) => nodesTouched(older, files)))];
  const place = { client, project, branch };
  const commit = changedFiles(base, files).length
    ? await flowSave(place, `Try ${nodes.slice(0, 3).join(", ") || "the flow"}${nodes.length > 3 ? " and more" : ""}`)
    : useFlowDocument.getState().commit;
  const next: Try = { project, env, commit, run: "", nodes };
  // Without a target, a build would take everything that is stale.
  if (nodes.length) {
    const address = { path: { project }, query: { env } };
    const { data } = await runCreate({
      ...address,
      body: { targets: nodes.map((name) => `${name}+`) },
      throwOnError: true,
    });
    Object.assign(next, { run: data.id, commit: data.commit });
    void client.invalidateQueries({ queryKey: runListQueryKey(address) });
  }
  useTries.getState().put(key, next);
  return next;
}
