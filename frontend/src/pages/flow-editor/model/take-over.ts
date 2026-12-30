import { t } from "@lingui/core/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { flowMerge } from "@/features/file-save";
import { errorText } from "@/shared/api";

/** Puts the unsaved edit on the newest version of the branch. The answer says whether both changed the same lines. */
export function useTakeOver() {
  const { project, branch } = useEnvironment();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => ({ conflict: await flowMerge({ client, project, branch }) }),
    onSuccess: ({ conflict }) => {
      if (conflict)
        toast.warning(t`Both sides changed the same lines. Resolve the marked places in the YAML view, then save`);
      else toast.success(t`Merged with the newer version. Save to keep it`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
}
