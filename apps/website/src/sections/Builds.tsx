import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Label } from "@datenstrecke/ui/components/label";
import { useState } from "react";

import { Diff } from "../components/Diff";
import { Flow } from "../components/Flow";
import { Heading } from "../components/Heading";
import { PlanTable } from "../components/PlanTable";
import { TextLink } from "../components/TextLink";
import { docs } from "../links";
import { type Action, type Edit, EDITS, type Row, type Step } from "../plans";

/** The plan in one sentence. */
function summary(plan: Row[]) {
  const count = (action: Action) => plan.filter((row) => row.action === action).length;
  const [build, reuse, keep] = [count("build"), count("reuse"), count("keep")];
  const parts = [
    build ? `${build} ${build === 1 ? "step builds" : "steps build"}` : "Nothing builds",
    ...(reuse ? [`${reuse} ${reuse === 1 ? "is" : "are"} reused`] : []),
    ...(keep ? [`${keep} is kept`] : []),
  ];
  return `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}.`;
}

export function Builds() {
  const [step, setStep] = useState<Step>("join_features");
  const [asked, setAsked] = useState(false);
  const { file, diff, plan: usual, onRequest }: Edit = EDITS[step];
  const plan = asked && onRequest ? onRequest : usual;
  return (
    <section
      id="builds"
      className="my-section border-y paper bg-top [--grid:rgb(77_162_255/22%)] py-[calc(var(--spacing-section)*1.25)]"
    >
      <div className="wrap">
        <Heading title="Change one step, and only what follows is built again">
          Every result is kept with a fingerprint of all that it was made from. A build compares fingerprints and skips
          the rest. Pick a step of the churn example to see what an edit there would build.
        </Heading>
        <div className="grid items-start gap-12 lg:grid-cols-[minmax(0,11fr)_minmax(0,13fr)] lg:gap-14">
          <Flow plan={plan} edited={step} onEdit={setStep} />
          <div className="min-w-0">
            <Diff file={file} diff={diff} />
            <p aria-live="polite" className="mt-6 text-[1.1875rem] font-bold">
              {summary(plan)}
            </p>
            {onRequest && (
              <Label className="mt-3 w-fit text-base">
                <Checkbox checked={asked} onCheckedChange={(checked) => setAsked(checked === true)} />
                <span>
                  Also run <code className="font-mono">train_churn</code>
                </span>
              </Label>
            )}
            <PlanTable plan={plan} />
            <p className="mt-4.5 text-[0.9375rem] text-muted-foreground">
              These plans come from <code className="font-mono">datenstrecke plan</code>, run once for each edit.
            </p>
          </div>
        </div>
        <p className="mt-12 max-w-[44em]">
          Branches work the same way. A new branch sees production data at once, and stores only what you change on it.{" "}
          <TextLink href={docs("concepts/snapshots")}>How snapshots work</TextLink>
        </p>
      </div>
    </section>
  );
}
