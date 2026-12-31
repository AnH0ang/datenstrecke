import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { WaypointsIcon } from "lucide-react";

import type { BindingView } from "@/shared/api";
import { Ago, Hint, StatusBadge } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";

import { placeOf } from "../model/connection-types";

type Binding = Pick<BindingView, "type" | "config" | "tested_at" | "test_error"> &
  Partial<Pick<BindingView, "shared" | "refusal">>;

/** Where a binding leads, in a cell of a list, and how its last test ended. */
export function BindingCell({ binding }: { binding: Binding | undefined }) {
  if (!binding)
    return (
      <StatusBadge tone="neutral">
        <Trans>Not bound</Trans>
      </StatusBadge>
    );
  return (
    <>
      <span className="flex items-center gap-2">
        {binding.shared && (
          <Hint text={t`Through the shared connection ${binding.shared}, which an administrator keeps`}>
            <span tabIndex={0} className="relative shrink-0">
              <WaypointsIcon className="size-3.5" aria-label={t`Shared connection ${binding.shared}`} />
            </span>
          </Hint>
        )}
        {binding.refusal ? (
          <Hint text={binding.refusal}>
            <span tabIndex={0} className="relative">
              <StatusBadge tone="destructive">
                <Trans>Not allowed any more</Trans>
              </StatusBadge>
            </span>
          </Hint>
        ) : (
          <>
            <Badge variant="outline" className="font-normal">
              {binding.type}
            </Badge>
            <span className="max-w-48 truncate font-mono text-xs">{placeOf(binding.config)}</span>
          </>
        )}
      </span>
      {binding.tested_at && (
        <span
          className={`text-xs ${binding.test_error ? "text-destructive-ink" : "text-muted-foreground"}`}
          title={binding.test_error}
        >
          {binding.test_error ? t`Test failed` : t`Tested`} <Ago at={binding.tested_at} />
        </span>
      )}
    </>
  );
}
