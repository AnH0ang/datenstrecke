/** Unsaved edits, and a newer version of the branch that somebody else has saved in the meantime. */
import type { Files } from "./graph";

export type Base = Record<string, { hash: string | null; content: string }>;
export type Newest = { path: string; hash: string; content: string }[];
/** A file that differs between two versions of the branch. One that is not there has no text. */
type Changed = { path: string; before: string | undefined; after: string | undefined };

/** What the branch has in another version than the one that is being edited. */
export function filesNewer(base: Base, newest: Newest): Changed[] {
  const now = new Map(newest.map((file) => [file.path, file]));
  return [...new Set([...Object.keys(base), ...now.keys()])]
    .filter((path) => base[path]?.hash !== now.get(path)?.hash)
    .toSorted()
    .map((path) => ({ path, before: base[path]?.content, after: now.get(path)?.content }));
}

/** The newer files that the edit has changed as well. Only the server can merge their texts. */
export const filesShared = (base: Base, files: Files, newest: Newest): string[] =>
  filesNewer(base, newest).flatMap(({ path, before, after }) => {
    const own = files[path];
    return own === undefined || after === undefined || own === before || own === after ? [] : [path];
  });

/**
 * The edit on top of the newer version. Nobody's text is lost: a file that one side deleted and the other one changed
 * stays as it was changed. `merged` has the texts of the shared files.
 */
export function filesRebase(base: Base, files: Files, newest: Newest, merged: Files): Files {
  const result = { ...files };
  for (const { path, before, after } of filesNewer(base, newest)) {
    const own = files[path];
    const text = merged[path] ?? (own === undefined || own === before ? after : own);
    if (text === undefined) delete result[path];
    else result[path] = text;
  }
  return result;
}
