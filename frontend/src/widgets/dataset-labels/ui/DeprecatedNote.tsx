import { ArchiveIcon } from "lucide-react";

import type { NodeState } from "@/shared/api";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";

import { InsteadLink } from "./InsteadLink";

/** Says on the page of a deprecated dataset what to use in its place. */
export function DeprecatedNote({ state }: { state: Pick<NodeState, "kind" | "trust" | "instead"> }) {
  if (state.trust !== "deprecated") return null;
  return (
    <Alert>
      <ArchiveIcon />
      <AlertTitle>Do not build on it any more</AlertTitle>
      <AlertDescription>
        <p>
          {state.instead && (
            <>
              Use <InsteadLink kind={state.kind} instead={state.instead} /> instead.{" "}
            </>
          )}
          The check warns about everything that still reads it.
        </p>
      </AlertDescription>
    </Alert>
  );
}
