import { beforeEach, expect, test } from "vitest";

import { filesNewer, filesShared, type Newest } from "./rebase";
import { changedFiles, useFlowDocument } from "./store";

const version = (texts: Record<string, string>): Newest =>
  Object.entries(texts).map(([path, content]) => ({ path, content, hash: `#${content}` }));
const edit = (path: string, text: string | undefined) =>
  useFlowDocument.getState().edit((files) => {
    const { [path]: _, ...rest } = files;
    return text === undefined ? rest : { ...rest, [path]: text };
  });
const state = () => useFlowDocument.getState();

beforeEach(() => state().open("shop@work", "c1", version({ a: "a1", b: "b1", c: "c1" })));

test("what somebody else has saved is found by its hash", () => {
  expect(filesNewer(state().base, version({ a: "a1", b: "b2", d: "d1" }))).toEqual([
    { path: "b", before: "b1", after: "b2" },
    { path: "c", before: "c1", after: undefined },
    { path: "d", before: undefined, after: "d1" },
  ]);
});

test("the edit goes on top of the newer version, and only its own files are left to save", () => {
  edit("a", "mine");
  const newest = version({ a: "a1", b: "b2", d: "d1" });
  expect(filesShared(state().base, state().files, newest)).toEqual([]);
  state().rebase("c2", newest, {});
  expect(state().files).toEqual({ a: "mine", b: "b2", d: "d1" });
  expect(changedFiles(state().base, state().files)).toEqual([{ path: "a", content: "mine", base_hash: "#a1" }]);
  // Undo takes back the own edit, and nothing of the other person.
  state().undo();
  expect(state().files).toEqual({ a: "a1", b: "b2", d: "d1" });
  state().redo();
  expect(state().files).toEqual({ a: "mine", b: "b2", d: "d1" });
});

test("what both have changed is merged, and undo does not bring back the older text", () => {
  edit("b", "mine");
  edit("b", "mine too");
  edit("a", "a2");
  const newest = version({ a: "a1", b: "b2", c: "c1" });
  expect(filesShared(state().base, state().files, newest)).toEqual(["b"]);
  state().rebase("c2", newest, { b: "merged" });
  expect(state().files).toEqual({ a: "a2", b: "merged", c: "c1" });
  expect(changedFiles(state().base, state().files).map((file) => file.base_hash)).toEqual(["#a1", "#b2"]);
  state().undo();
  expect(state().files).toEqual({ a: "a1", b: "b2", c: "c1" });
});

test("a file that one side deletes and the other one changes stays with its change", () => {
  edit("b", "mine");
  edit("c", undefined);
  const newest = version({ a: "a1", c: "c2" });
  expect(filesShared(state().base, state().files, newest)).toEqual([]);
  state().rebase("c2", newest, {});
  expect(state().files).toEqual({ a: "a1", b: "mine", c: "c2" });
  expect(changedFiles(state().base, state().files)).toEqual([{ path: "b", content: "mine", base_hash: null }]);
});
