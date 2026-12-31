import { create } from "zustand";

import type { Files } from "./graph";
import { type Base, filesNewer, filesRebase, type Newest } from "./rebase";

type FlowDocument = {
  /** Project and branch that the document belongs to. */
  key: string;
  commit: string;
  base: Base;
  files: Files;
  past: Files[];
  future: Files[];
  lastEdit: { tag: string; at: number };
  open: (key: string, commit: string, files: { path: string; hash: string; content: string }[]) => void;
  /** Apply an edit. Edits with one tag that follow each other closely are one step of the history. */
  edit: (change: (files: Files) => Files, tag?: string) => void;
  undo: () => void;
  redo: () => void;
  discard: () => void;
  saved: (commit: string, files: { path: string; hash: string | null; content: string | null }[]) => void;
  /** Put the edit on a newer version of the branch. `merged` has the files that both sides changed. */
  rebase: (commit: string, newest: Newest, merged: Files) => void;
};

const BURST = 1000;

export const useFlowDocument = create<FlowDocument>((set) => ({
  key: "",
  commit: "",
  base: {},
  files: {},
  past: [],
  future: [],
  lastEdit: { tag: "", at: 0 },
  open: (key, commit, files) =>
    set({
      key,
      commit,
      base: Object.fromEntries(files.map(({ path, hash, content }) => [path, { hash, content }])),
      files: Object.fromEntries(files.map(({ path, content }) => [path, content])),
      past: [],
      future: [],
      lastEdit: { tag: "", at: 0 },
    }),
  edit: (change, tag = "") =>
    set((state) => {
      const files = change(state.files);
      if (files === state.files) return state;
      const now = Date.now();
      const burst = tag !== "" && tag === state.lastEdit.tag && now - state.lastEdit.at < BURST;
      return { files, past: burst ? state.past : [...state.past, state.files], future: [], lastEdit: { tag, at: now } };
    }),
  undo: () =>
    set((state) => {
      const files = state.past.at(-1);
      if (!files) return state;
      return {
        files,
        past: state.past.slice(0, -1),
        future: [state.files, ...state.future],
        lastEdit: { tag: "", at: 0 },
      };
    }),
  redo: () =>
    set((state) => {
      const [files, ...future] = state.future;
      if (!files) return state;
      return { files, past: [...state.past, state.files], future, lastEdit: { tag: "", at: 0 } };
    }),
  discard: () =>
    set((state) => ({
      files: Object.fromEntries(Object.entries(state.base).map(([path, { content }]) => [path, content])),
      past: [...state.past, state.files],
      future: [],
    })),
  saved: (commit, written) =>
    set((state) => {
      const [base, files] = [{ ...state.base }, { ...state.files }];
      for (const { path, hash, content } of written) {
        if (content === null) {
          delete base[path];
          delete files[path];
        } else {
          base[path] = { hash, content };
          files[path] = content;
        }
      }
      return { commit, base, files };
    }),
  rebase: (commit, newest, merged) =>
    set(({ base, files, past, future }) => {
      const newer = filesNewer(base, newest);
      // Undo must not bring back an older text of what somebody else has changed, so such a step is left out.
      const steps = (states: Files[]) =>
        states
          .filter((state) => newer.every(({ path, before }) => state[path] === before))
          .map((state) => filesRebase(base, state, newest, {}));
      return {
        commit,
        base: Object.fromEntries(newest.map(({ path, hash, content }) => [path, { hash, content }])),
        files: filesRebase(base, files, newest, merged),
        past: steps(past),
        future: steps(future),
        lastEdit: { tag: "", at: 0 },
      };
    }),
}));

/** Paths whose text differs from the branch. A deleted file has no text. */
export function changedFiles(
  base: Base,
  files: Files,
): { path: string; content: string | null; base_hash: string | null }[] {
  return [...new Set([...Object.keys(base), ...Object.keys(files)])]
    .filter((path) => base[path]?.content !== files[path])
    .toSorted()
    .map((path) => ({ path, content: files[path] ?? null, base_hash: base[path]?.hash ?? null }));
}

/** The unsaved text of changed files, as the server takes it for checks and previews. */
export const overridesOf = (base: Base, files: Files): Record<string, string> =>
  Object.fromEntries(
    changedFiles(base, files).flatMap(({ path, content }) => (content === null ? [] : [[path, content]])),
  );
