import type { Loss } from "@/entities/flow";
import type { ChangeGetOutput, ContractGetOutput } from "@/shared/api";

/** Whether somebody else has to approve the branch before it can be published, and why. */
export type Asked = {
  required: boolean;
  /** Nobody has approved the last commit yet. */
  missing: boolean;
  /** What the branch does to certified datasets, in words. Empty if only the project asks for it. */
  because: string[];
};

/** The server decides about the contract, and again when the branch is published. */
export function askedOf(review: ChangeGetOutput["review"], contract: ContractGetOutput | undefined): Asked {
  const because = [
    ...(contract?.breaches ?? []).map(({ dataset, column, before, after }) =>
      !column
        ? `${dataset} goes away`
        : after
          ? `${dataset}.${column} changes from ${before} to ${after}`
          : `${dataset} loses ${column}`,
    ),
    ...(contract?.unknown ?? []).map((name) => `nobody can tell the columns of ${name} before it is built here`),
  ];
  const required = review.required || because.length > 0;
  return { required, missing: required && !review.approvals.some((item) => item.counts), because };
}

/** The certified datasets that a loss takes something away from: its own, or one further down. */
export function certifiedIn(loss: Loss, contract: ContractGetOutput | undefined): string[] {
  const spots = [loss, ...loss.along];
  const hit = (contract?.breaches ?? []).filter(({ dataset, column }) =>
    spots.some((spot) => spot.dataset === dataset && (spot.column === column || !column)),
  );
  return [...new Set(hit.map((breach) => breach.dataset))];
}
