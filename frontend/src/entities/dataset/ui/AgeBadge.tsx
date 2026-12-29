import type { NodeState } from "@/shared/api";
import { Hint, StatusBadge } from "@/shared/kit";

/** Says that `prod` holds an older snapshot than the dataset promises. */
export function AgeBadge({ state }: { state: Pick<NodeState, "outdated" | "max_age"> }) {
  if (!state.outdated) return null;
  return (
    <Hint text={`Its snapshot may get ${state.max_age} old, and nothing newer has come since`}>
      <span className="relative" tabIndex={0}>
        <StatusBadge tone="warning">Too old</StatusBadge>
      </span>
    </Hint>
  );
}
