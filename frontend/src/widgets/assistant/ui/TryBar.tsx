import { FlaskConicalIcon, GitMergeIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { errorCode, errorDetails, errorText } from "@/shared/api";
import { ActionButton, Name } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Spinner } from "@/shared/ui/spinner";

import type { Assistant } from "../model/use-assistant";

export type Trying = Assistant["trying"];

/** The one click that saves and builds. It counts once, so the next edit needs another one. */
export function TryBar({
  trying: { blocked, pending, error, unsaved, dirty, merge, merging },
  known,
  again = false,
  onTry,
}: {
  trying: Trying;
  /** What the answer changed. Whatever else is not saved goes along, and the person has to know that. */
  known: string[];
  again?: boolean;
  onTry: () => void;
}) {
  const { branch } = useEnvironment();
  const others = unsaved.filter((name) => !known.includes(name));
  const stale = errorCode(error) === "stale_file";
  return (
    <div className="space-y-2 border-t px-3 py-2.5">
      <p className="text-xs text-muted-foreground">
        {dirty ? (
          <>
            Saves this on <Name>{branch}</Name>, builds what changed, and compares it with prod.
          </>
        ) : (
          "Builds what changed, and compares it with prod."
        )}
        {others.length > 0 && (
          <>
            {" "}
            Your other unsaved edits go along: <Name>{others.join(", ")}</Name>.
          </>
        )}
      </p>
      {error !== null && !pending && (
        <div role="alert" className="space-y-1.5 text-sm">
          <p className="wrap-break-word text-destructive-ink">
            {stale
              ? "Somebody saved a newer version meanwhile, so nothing was saved."
              : dirty
                ? errorText(error)
                : `It is saved, but not built: ${errorText(error)}`}
          </p>
          {!stale &&
            errorDetails(error)
              .slice(0, 3)
              .map((text) => (
                <p key={text} className="text-xs wrap-break-word text-muted-foreground">
                  {text}
                </p>
              ))}
          {stale && (
            <Button size="xs" variant="outline" disabled={merging} onClick={merge}>
              <GitMergeIcon /> Merge it into my edit
            </Button>
          )}
        </div>
      )}
      <ActionButton size="sm" blocked={blocked} disabled={pending || merging} onClick={onTry}>
        {pending ? <Spinner /> : <FlaskConicalIcon />} {again ? "Try it again" : "Try it on this branch"}
      </ActionButton>
    </div>
  );
}
