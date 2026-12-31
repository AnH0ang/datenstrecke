import { t } from "@lingui/core/macro";
import { cn } from "cn";

import { errorCode, errorText } from "@/shared/api";

/** Why there are no rows, or no new ones. */
export function Problem({ error, blocked }: { error: unknown; blocked: string | undefined }) {
  if (!blocked && !error) return null;
  const offline = errorCode(error) === "pool_offline" || errorCode(error) === "temporal_offline";
  return (
    <p
      className={cn("shrink-0 border-b px-4 py-2 text-sm", offline ? "text-warning-ink" : "text-destructive-ink")}
      role="alert"
    >
      {blocked ?? (offline ? t`${errorText(error)}. Editing and building still work.` : errorText(error))}
    </p>
  );
}
