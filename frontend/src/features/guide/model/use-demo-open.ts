import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";

import { demoOpenMutation, errorText, projectListQueryKey, runOwnListQueryKey } from "@/shared/api";

import { guideOffer } from "./store";

/** Opens the demo project with the guide. The first time, the server makes it and starts to build it. */
export function useDemoOpen() {
  const client = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    ...demoOpenMutation(),
    onSuccess: async ({ slug }) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: projectListQueryKey() }),
        client.invalidateQueries({ queryKey: runOwnListQueryKey() }),
      ]);
      guideOffer(slug);
      void navigate({ to: "/projects/$project/overview", params: { project: slug }, search: { env: "prod" } });
    },
    onError: (error) => toast.error(errorText(error)),
  });
}
