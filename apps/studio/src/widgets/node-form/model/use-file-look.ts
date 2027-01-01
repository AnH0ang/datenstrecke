import { useQueryClient } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { formatName } from "./place";
import { fileLookOptions } from "@/shared/api";

import type { FileLook } from "./file-look";

const SEEN = new Set(["csv", "tsv", "excel", "ods"]);

/** Whether a look at a file can say anything. Other formats say themselves how to read them. */
export const isSeen = (path: string, format = "") => SEEN.has(formatName({ path, ...(format ? { format } : {}) }));

/** Looks into a file of a connection. Nothing comes back when that fails, because a dataset can be added without it. */
export function useFileLook() {
  const { project, query } = useEnvironment();
  const client = useQueryClient();
  return async (connection: string, path: string, sheet = ""): Promise<FileLook | undefined> => {
    if (!isSeen(path)) return undefined;
    try {
      return await client.fetchQuery({
        ...fileLookOptions({ path: { project, name: connection }, query: { ...query, path, sheet } }),
        // A file with the same name can be another one by now.
        staleTime: 0,
        retry: false,
      });
    } catch {
      return undefined;
    }
  };
}
