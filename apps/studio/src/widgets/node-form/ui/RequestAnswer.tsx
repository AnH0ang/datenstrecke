import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import type { Answer } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { bytes, duration } from "@/shared/lib/format";
import { FieldError } from "@datenstrecke/ui/components/field";

type Props = {
  answer: Answer;
  /** Where the definition looks for the rows. */
  rows: string;
  /** Whether the definition says how to go on. */
  paged: boolean;
  onRows: ((path: string) => void) | undefined;
};

/** What a web service sent back: how it went first, then the lists that can be the rows, then the answer itself. */
export function RequestAnswer({ answer, rows, paged, onRows }: Props) {
  // The status and the answer itself say it better than one more sentence.
  const refused = answer.status >= 400;
  const nested = refused ? [] : answer.lists.filter((item) => item.path);
  return (
    <div className="space-y-3 rounded-lg border p-3 text-sm" role="region" aria-label={t`Answer`}>
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={refused ? "destructive" : "success"}>
            {answer.status} {answer.reason}
          </StatusBadge>
          <span className="text-xs text-muted-foreground tabular-nums">
            {duration(answer.seconds)} · {bytes(answer.size)}
          </span>
        </div>
        <p className="truncate font-mono text-xs text-muted-foreground" title={answer.address}>
          {answer.address}
        </p>
      </div>
      {refused ? (
        answer.status === 401 && (
          <FieldError>
            <Trans>Check the sign-in of the connection</Trans>
          </FieldError>
        )
      ) : answer.error ? (
        <FieldError className="wrap-break-word">{answer.error}</FieldError>
      ) : (
        <p>
          {answer.rows === 0
            ? t`No rows. The columns come from the schema check, or from the last snapshot`
            : t`${plural(answer.rows ?? 0, { one: "# row", other: "# rows" })} with ${plural(answer.columns.length, { one: "# column", other: "# columns" })}`}
          {paged && `. ${answer.next ? t`The next page: ${answer.next}` : t`This is the only page`}`}
        </p>
      )}
      {nested.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-muted-foreground">
            <Trans>Lists in the answer. Click the one that holds the rows</Trans>
          </p>
          <ul className="space-y-1">
            {nested.map((item) => (
              <li key={item.path}>
                <button
                  type="button"
                  aria-pressed={item.path === rows}
                  disabled={!onRows}
                  onClick={() => onRows?.(item.path)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-md border border-transparent px-2 py-1 text-left font-mono text-xs",
                    item.path === rows ? "on-main border-border" : "hover:bg-accent",
                  )}
                >
                  <span className="truncate">{item.path}</span>
                  <span className="ml-auto shrink-0 font-sans">
                    {plural(item.rows, { one: "# row", other: "# rows" })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <pre className="max-h-72 overflow-auto rounded-md border border-border/20 bg-background p-2 font-mono text-xs">
        {answer.text || t`The answer is empty`}
      </pre>
    </div>
  );
}
