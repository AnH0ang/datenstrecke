import { t } from "@lingui/core/macro";

import type { Version } from "@/shared/api";

/** What a version is made of: the class of its estimator, the function that fitted it, or how many it combines. */
export function madeOf({ estimators }: Pick<Version, "estimators">): string {
  if (estimators.length > 1) return t`${estimators.length} estimators together`;
  return estimators[0]?.split(/[.:]/).at(-1) ?? "–";
}
