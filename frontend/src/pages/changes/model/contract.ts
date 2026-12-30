import { plural, t } from "@lingui/core/macro";

import type { Loss } from "@/entities/flow";
import type { ChangeGetOutput, ContractGetOutput } from "@/shared/api";
import { listed } from "@/shared/lib/format";

/** Whether somebody else has to approve the branch before it can be published, and why. */
export type Asked = {
  required: boolean;
  /** Nobody has approved the last commit yet. */
  missing: boolean;
  /** What the branch does to datasets that others count on, in words. Empty if only the project asks for it. */
  because: string[];
};

/** The server decides about the contract, and again when the branch is published. */
export function askedOf(review: ChangeGetOutput["review"], contract: ContractGetOutput | undefined): Asked {
  const because = [
    ...(contract?.breaches ?? []).map(({ dataset, column, before, after, readers, unshared }) => {
      const projects = listed(readers);
      const spot = `${dataset}.${column}`;
      if (unshared) return t`${dataset} is no longer shared with ${projects}`;
      // Only the ones in other projects. Who reads it here is on the same page.
      if (!readers.length)
        return !column
          ? t`${dataset} goes away`
          : after
            ? t`${spot} changes from ${before} to ${after}`
            : t`${dataset} loses ${column}`;
      if (!column)
        return plural(readers.length, {
          one: `${dataset}, which ${projects} reads, goes away`,
          other: `${dataset}, which ${projects} read, goes away`,
        });
      return after
        ? plural(readers.length, {
            one: `${spot} changes from ${before} to ${after}, which ${projects} reads`,
            other: `${spot} changes from ${before} to ${after}, which ${projects} read`,
          })
        : plural(readers.length, {
            one: `${dataset} loses ${column}, which ${projects} reads`,
            other: `${dataset} loses ${column}, which ${projects} read`,
          });
    }),
    ...(contract?.unknown ?? []).map((name) => t`nobody can tell the columns of ${name} before it is built here`),
  ];
  const required = review.required || because.length > 0;
  return { required, missing: required && !review.approvals.some((item) => item.counts), because };
}

/** The datasets that others count on and a loss takes something away from: its own, or one further down. */
export function promisedIn(loss: Loss, contract: ContractGetOutput | undefined): string[] {
  const spots = [loss, ...loss.along];
  const hit = (contract?.breaches ?? []).filter(({ dataset, column }) =>
    spots.some((spot) => spot.dataset === dataset && (spot.column === column || !column)),
  );
  return [...new Set(hit.map((breach) => breach.dataset))];
}
