import { t } from "@lingui/core/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { fileParse, type Files, MANIFEST } from "@/entities/flow";
import { commitCreate, errorText, fileGetOptions, fileGetQueryKey, flowFileListQueryKey } from "@/shared/api";

/** Commits files to the current branch, outside the flow editor. `quiet` leaves it to the caller to say so. */
export function useFileSave({ quiet = false } = {}) {
  const { path, branch } = useEnvironment();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({
      message,
      files,
    }: {
      message: string;
      files: { path: string; content: string | null; base_hash: string | null }[];
    }) => (await commitCreate({ path, body: { branch, message, files }, throwOnError: true })).data,
    onSuccess: async (_, { files }) => {
      await Promise.all([
        ...files.map((file) =>
          client.invalidateQueries({
            queryKey: fileGetQueryKey({ path: { ...path, path: file.path }, query: { ref: branch } }),
          }),
        ),
        client.invalidateQueries({ queryKey: flowFileListQueryKey({ path, query: { ref: branch } }) }),
        client.invalidateQueries({ queryKey: [{ _id: "fileList" }] }),
        client.invalidateQueries({ queryKey: [{ _id: "agentsFileGet" }] }),
        client.invalidateQueries({ queryKey: [{ _id: "branchList" }] }),
        client.invalidateQueries({ queryKey: [{ _id: "reportList" }] }),
      ]);
      if (!quiet) toast.success(t`Saved to ${branch}`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
}

/** The manifest of the branch, with a way to change and commit it. */
export function useManifest() {
  const { path, branch } = useEnvironment();
  const found = useQuery(fileGetOptions({ path: { ...path, path: MANIFEST }, query: { ref: branch } }));
  const save = useFileSave();
  const content = found.data?.content ?? "";
  return {
    query: found,
    value: fileParse(content).value,
    saving: save.isPending,
    change: (message: string, edit: (files: Files) => Files, done?: () => void) =>
      save.mutate(
        {
          message,
          files: [
            {
              path: MANIFEST,
              content: edit({ [MANIFEST]: content })[MANIFEST] ?? content,
              base_hash: found.data?.hash ?? null,
            },
          ],
        },
        done ? { onSuccess: done } : {},
      ),
  };
}
