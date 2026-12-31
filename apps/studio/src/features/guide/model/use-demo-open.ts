import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { demoOpenMutation, errorText, projectListQueryKey, runOwnListQueryKey } from "@/shared/api";

import { useGuideShow } from "./use-guide-show";

/** Opens the demo project at a step of the guide. The first time, the server makes it and starts to build it. */
export function useDemoOpen() {
  const client = useQueryClient();
  const show = useGuideShow();
  return useMutation({
    ...demoOpenMutation(),
    onSuccess: async ({ slug }) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: projectListQueryKey() }),
        client.invalidateQueries({ queryKey: runOwnListQueryKey() }),
        show(slug),
      ]);
    },
    onError: (error) => toast.error(errorText(error)),
  });
}
