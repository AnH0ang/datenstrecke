import { reasonText } from "@/entities/run";
import type { PlanStep } from "@/shared/api";

const BUILT = "already built with this definition";

/** The datasets of a step. One that is there already says what it still needs before it is the current one. */
const named = (step: PlanStep) =>
  step.action === "reuse" && !step.settled && step.reason !== BUILT
    ? step.outputs.map((name) => `${name} (${reasonText(step.reason)})`)
    : step.outputs;

/** What the next build of prod does with each dataset, once a branch is published. */
export function planGroups(steps: PlanStep[], branch: string) {
  const names = (wanted: (step: PlanStep) => boolean) => steps.filter(wanted).flatMap(named);
  const isOpen = (step: PlanStep) => step.action === "reuse" && !step.settled;
  return {
    builds: names((step) => step.action === "build"),
    taken: names((step) => isOpen(step) && step.found_in === branch),
    // From an earlier build of prod, which can wait for an approval, or from another branch.
    there: names((step) => isOpen(step) && step.found_in !== branch),
    stays: names((step) => step.action === "reuse" && step.settled),
    keeps: names((step) => step.action === "keep"),
  };
}
