import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { errorText, sessionGetQueryKey, usageAnswerMutation } from "@/shared/api";

/** Keeps the answer on the server, so it holds in every browser and also for what the server itself sends. */
export function useUsageAnswer() {
  const client = useQueryClient();
  return useMutation({
    ...usageAnswerMutation(),
    // `UsageTracking` then starts or stops.
    onSuccess: () => client.invalidateQueries({ queryKey: sessionGetQueryKey() }),
    onError: (error) => toast.error(errorText(error)),
  });
}
