import { Trans } from "@lingui/react/macro";
import { ArchiveIcon } from "lucide-react";

import type { NodeState } from "@/shared/api";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";

import { InsteadLink } from "./InsteadLink";

/** Says on the page of a deprecated dataset what to use in its place. */
export function DeprecatedNote({ state }: { state: Pick<NodeState, "kind" | "trust" | "instead"> }) {
  if (state.trust !== "deprecated") return null;
  return (
    <Alert>
      <ArchiveIcon />
      <AlertTitle>
        <Trans>Do not build on it any more</Trans>
      </AlertTitle>
      <AlertDescription>
        <p>
          {state.instead && (
            <Trans>
              Use <InsteadLink kind={state.kind} instead={state.instead} /> instead.
            </Trans>
          )}{" "}
          <Trans>The check warns about everything that still reads it.</Trans>
        </p>
      </AlertDescription>
    </Alert>
  );
}
