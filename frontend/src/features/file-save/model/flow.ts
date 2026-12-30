import { t } from "@lingui/core/macro";
import type { QueryClient } from "@tanstack/react-query";

import { changedFiles, type Files, filesShared, useFlowDocument } from "@/entities/flow";
import { branchListQueryKey, commitCreate, fileMerge, flowFileList, flowFileListQueryKey } from "@/shared/api";

type Place = { client: QueryClient; project: string; branch: string };

function documentOf({ project, branch }: Place) {
  const found = useFlowDocument.getState();
  if (found.key !== `${project}@${branch}`) throw new Error(t`Another branch is open, so nothing was saved`);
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
 * Puts the unsaved edit on the newest version of the branch, which saves nothing. The server merges what both sides
 * have changed. Says whether they changed the same lines, which are marked then.
 */
export async function flowMerge(place: Place): Promise<boolean> {
  const { client, project, branch } = place;
  const path = { project };
  for (;;) {
    const { data: newest } = await flowFileList({ path, query: { ref: branch }, throwOnError: true });
    const { base, files, rebase } = documentOf(place);
    const merges = await Promise.all(
      filesShared(base, files, newest.files).map(async (file) => {
        const body = { branch, path: file, base_hash: base[file]?.hash ?? null, content: files[file] ?? "" };
        return { file, ...(await fileMerge({ path, body, throwOnError: true })).data };
      }),
    );
    // Somebody has typed or saved once more in the meantime, so it starts again.
    const still = merges.every(({ file, base_hash: hash }) =>
      newest.files.some((other) => other.path === file && other.hash === hash),
    );
    if (!still || documentOf(place).files !== files) continue;
    const merged: Files = Object.fromEntries(merges.map(({ file, content }) => [file, content]));
    rebase(newest.commit, newest.files, merged);
    client.setQueryData(flowFileListQueryKey({ path, query: { ref: branch } }), newest);
    return merges.some((item) => item.conflict);
  }
}
