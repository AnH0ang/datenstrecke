import type { QueryClient } from "@tanstack/react-query";

import { changedFiles, useFlowDocument } from "@/entities/flow";
import { branchListQueryKey, commitCreate, fileMerge, flowFileListQueryKey } from "@/shared/api";

type Place = { client: QueryClient; project: string; branch: string };

function documentOf({ project, branch }: Place) {
  const found = useFlowDocument.getState();
  if (found.key !== `${project}@${branch}`) throw new Error("Another branch is open, so nothing was saved");
  return found;
}

/** Commits everything that is edited in the open flows, and gives back the commit. */
export async function flowSave(place: Place, message: string): Promise<string> {
  const { client, project, branch } = place;
  const { base, files } = documentOf(place);
  const { data } = await commitCreate({
    path: { project },
    body: { branch, message, files: changedFiles(base, files) },
    throwOnError: true,
  });
  const now = useFlowDocument.getState();
  if (now.key === `${project}@${branch}`) {
    // Somebody can go on typing while the server saves, and that stays an edit.
    const later = Object.entries(now.files).filter(([path, text]) => text !== files[path]);
    now.saved(data.commit, data.files);
    if (later.length) now.edit((saved) => ({ ...saved, ...Object.fromEntries(later) }));
  }
  void client.invalidateQueries({ queryKey: flowFileListQueryKey({ path: { project }, query: { ref: branch } }) });
  void client.invalidateQueries({ queryKey: branchListQueryKey({ path: { project } }) });
  return data.commit;
}

/** Commits files that are no part of the open flows, such as flow tests. */
export async function filesSave(
  { client, project, branch }: Place,
  message: string,
  files: { path: string; content: string; base_hash: string | null }[],
): Promise<void> {
  await commitCreate({ path: { project }, body: { branch, message, files }, throwOnError: true });
  for (const operation of ["fileList", "fileGet", "branchList", "changeGet"])
    void client.invalidateQueries({ queryKey: [{ _id: operation }] });
}

/**
 * Brings what somebody else has saved meanwhile into the edit, which is not saved by that. Says whether both sides
 * changed the same lines, which are then marked in the text.
 */
export async function flowMerge(place: Place): Promise<boolean> {
  const { project, branch } = place;
  const { base, files } = documentOf(place);
  const merged: { path: string; content: string; hash: string }[] = [];
  let conflict = false;
  for (const file of changedFiles(base, files)) {
    if (file.content === null || file.base_hash === null) continue;
    const { data } = await fileMerge({
      path: { project },
      body: { branch, path: file.path, base_hash: file.base_hash, content: file.content },
      throwOnError: true,
    });
    merged.push({ path: file.path, content: data.content, hash: data.base_hash });
    conflict ||= data.conflict;
  }
  const state = documentOf(place);
  useFlowDocument.setState({
    base: {
      ...state.base,
      ...Object.fromEntries(
        merged.map((file) => [file.path, { hash: file.hash, content: state.base[file.path]?.content ?? "" }]),
      ),
    },
  });
  state.edit((before) => ({ ...before, ...Object.fromEntries(merged.map((file) => [file.path, file.content])) }));
  return conflict;
}
