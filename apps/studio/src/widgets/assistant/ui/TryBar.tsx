import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { FlaskConicalIcon, GitMergeIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { errorCode, errorDetails, errorText } from "@/shared/api";
import { ActionButton, Name } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";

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
            <Trans>
              Saves this on <Name>{branch}</Name>, builds what changed, and compares it with prod.
            </Trans>
          </>
        ) : (
          t`Builds what changed, and compares it with prod.`
        )}
        {others.length > 0 && (
          <>
            <Trans>
              {" "}
              Your other unsaved edits go along: <Name>{others.join(", ")}</Name>.
            </Trans>
          </>
        )}
      </p>
      {error !== null && !pending && (
        <div role="alert" className="space-y-1.5 text-sm">
          <p className="wrap-break-word text-destructive-ink">
            {stale
              ? t`Somebody saved a newer version meanwhile, so nothing was saved.`
              : dirty
                ? errorText(error)
                : t`It is saved, but not built: ${errorText(error)}`}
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
              <GitMergeIcon /> <Trans>Merge it into my edit</Trans>
            </Button>
          )}
        </div>
      )}
      <ActionButton size="sm" blocked={blocked} disabled={pending || merging} onClick={onTry}>
        {pending ? <Spinner /> : <FlaskConicalIcon />} {again ? t`Try it again` : t`Try it on this branch`}
      </ActionButton>
    </div>
  );
}
