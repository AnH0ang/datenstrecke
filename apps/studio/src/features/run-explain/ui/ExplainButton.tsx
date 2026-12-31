import { Trans } from "@lingui/react/macro";
import { useNavigate } from "@tanstack/react-router";
import { SparklesIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { Button } from "@datenstrecke/ui/components/button";

import { useHandover } from "../model/handover";

/** Asks the assistant why a step failed. The answer comes beside the canvas, where a change can be seen and undone. */
export function ExplainButton({ run, step }: { run: string; step: string }) {
  const { project, env, allowed } = useEnvironment();
  const navigate = useNavigate();
  const hand = useHandover((state) => state.hand);
  if (allowed("assistant:use")) return null;
  return (
    <Button
      size="sm"
      variant="secondary"
      className="shrink-0"
      onClick={() => {
        hand({ project, env, run, step });
        void navigate({ to: "/projects/$project", params: { project }, search: { env, ...(step && { node: step }) } });
      }}
    >
      <SparklesIcon /> <Trans>Explain</Trans>
    </Button>
  );
}
