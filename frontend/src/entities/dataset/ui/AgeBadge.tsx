import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import type { NodeState } from "@/shared/api";
import { Hint, StatusBadge } from "@/shared/kit";

/** Says that `prod` holds an older snapshot than the dataset promises. */
export function AgeBadge({ state }: { state: Pick<NodeState, "outdated" | "max_age"> }) {
  if (!state.outdated) return null;
  const age = state.max_age;
  return (
    <Hint text={t`Its snapshot may get ${age} old, and nothing newer has come since`}>
      <span className="relative" tabIndex={0}>
        <StatusBadge tone="warning">
          <Trans>Too old</Trans>
        </StatusBadge>
      </span>
    </Hint>
  );
}
