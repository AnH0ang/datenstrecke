import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CheckIcon, ChevronRightIcon, CircleDashedIcon, TriangleAlertIcon, XIcon } from "lucide-react";
import { useEffect, useRef } from "react";

import { Ago, IconButton, StatusBadge } from "@/shared/kit";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { type Change, changeTitle, STEPS, stepState } from "../model/packages";

/** What uv printed. It follows the end while more is coming. */
function Log({ text }: { text: string }) {
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [text]);
  return (
    <pre
      ref={box}
      tabIndex={0}
      aria-label={t`What uv printed`}
      className="mt-2 max-h-64 overflow-auto rounded-lg border bg-muted p-4 font-mono text-xs leading-5 whitespace-pre-wrap"
    >
      {text.trim() || t`Nothing yet`}
    </pre>
  );
}

/** A change of the packages: how far it is while it runs, and why it failed. */
export function PackageProgress({
  change,
  known,
  onDismiss,
}: {
  change: Change;
  /** Whether the project had the package before. */
  known: boolean;
  onDismiss: () => void;
}) {
  const failed = change.status === "failed";
  return (
    <Card className="gap-4 py-5" aria-live="polite">
      <CardHeader className="px-5">
        <CardTitle className="flex flex-wrap items-center gap-2">
          {failed && <TriangleAlertIcon className="size-4 text-destructive-ink" />}
          {changeTitle(change, known)}
          <StatusBadge tone={failed ? "destructive" : "info"}>{failed ? t`Failed` : t`Running`}</StatusBadge>
        </CardTitle>
        <CardDescription>
          <Trans>
            <span className="font-mono">{change.requirement}</span>, started by {change.actor}{" "}
            <Ago at={change.created_at} />
          </Trans>
        </CardDescription>
        {failed && (
          <CardAction>
            <IconButton label={t`Dismiss`} onClick={onDismiss}>
              <XIcon />
            </IconButton>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="space-y-3 px-5">
        {failed ? (
          <p className="text-sm">
            {change.error}.{" "}
            <span className="text-muted-foreground">
              <Trans>Nothing was changed on the branch.</Trans>
            </span>
          </p>
        ) : (
          <ol className="space-y-2 text-sm">
            {STEPS.map(({ status, title }, index) => {
              const state = stepState(change, index);
              return (
                <li
                  key={status}
                  className={cn("flex items-center gap-2", state === "later" && "text-muted-foreground")}
                  aria-current={state === "now" ? "step" : undefined}
                >
                  {state === "done" ? (
                    <CheckIcon className="size-4 text-success-ink" />
                  ) : state === "now" ? (
                    <Spinner />
                  ) : (
                    <CircleDashedIcon className="size-4" />
                  )}
                  {title}
                </li>
              );
            })}
          </ol>
        )}
        <Collapsible>
          <CollapsibleTrigger className="group flex items-center gap-1 text-sm font-bold">
            <ChevronRightIcon className="size-4 transition-transform group-data-[state=open]:rotate-90" />
            <Trans>What uv printed</Trans>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <Log text={change.log} />
          </CollapsibleContent>
        </Collapsible>
      </CardContent>
    </Card>
  );
}
