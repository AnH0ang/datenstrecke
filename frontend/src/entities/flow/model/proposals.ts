/** The checks that the engine suggests for a dataset, and which of them are still missing. */

import { t } from "@lingui/core/macro";

import type { CheckProposal } from "@/shared/api";

import { checkKey, type Value } from "./graph";

const names = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : Object.keys(value ?? {}));

/** What a check looks at. Two that look at the same are not both needed. */
export function aspectsOf(check: Value): string[] {
  const key = checkKey(check);
  const inner = check[key] as Record<string, unknown>;
  switch (key) {
    case "not_null":
    case "accepted_values":
      return names(check[key]).map((column) => `${key} ${column}`);
    case "statistic":
    case "usual":
      return [`${key} ${String(inner.name)} ${String(inner.column)}`];
    default:
      return [key];
  }
}

/** The suggestions that no check covers yet. One for several columns keeps the ones that are left. */
export function proposalsLeft(proposals: CheckProposal[], checks: Value[]): CheckProposal[] {
  const covered = new Set(checks.flatMap(aspectsOf));
  return proposals.flatMap((proposal) => {
    const left = aspectsOf(proposal.check).filter((aspect) => !covered.has(aspect));
    if (!left.length) return [];
    if (left.length === aspectsOf(proposal.check).length || checkKey(proposal.check) !== "not_null") return [proposal];
    const columns = names(proposal.check.not_null).filter((column) => left.includes(`not_null ${column}`));
    return [{ ...proposal, title: t`No nulls in ${columns.join(", ")}`, check: { not_null: columns } }];
  });
}
