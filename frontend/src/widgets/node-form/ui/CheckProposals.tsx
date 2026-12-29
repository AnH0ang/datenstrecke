import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { PlusIcon, SparklesIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import type { Value } from "@/entities/flow";
import { checkProposalListOptions } from "@/shared/api";
import { Loaded } from "@/shared/kit";
import { Button } from "@/shared/ui/button";

import { proposalsLeft } from "../model/checks";

/** Checks that the current rows of a dataset pass already, each with what speaks for it. */
export function CheckProposals({
  node,
  checks,
  onAdd,
}: {
  node: string;
  checks: Value[];
  onAdd: (checks: Value[]) => void;
}) {
  const { path, query } = useEnvironment();
  // Where there is no check yet, they are the easiest way to start.
  const [open, setOpen] = useState(!checks.length);
  const found = useQuery({ ...checkProposalListOptions({ path: { ...path, node }, query }), enabled: open });
  if (!open) {
    return (
      <Button type="button" variant="secondary" size="sm" onClick={() => setOpen(true)}>
        <SparklesIcon /> <Trans>Suggest checks</Trans>
      </Button>
    );
  }
  return (
    <Loaded query={found}>
      {({ proposals }) => {
        const left = proposalsLeft(proposals, checks);
        if (!left.length) {
          return (
            <p className="text-sm text-muted-foreground">
              {proposals.length
                ? t`Every suggested check is there.`
                : t`Nothing to suggest yet. The suggestions come from the rows, so build the dataset first.`}
            </p>
          );
        }
        return (
          <section className="w-full rounded-lg border bg-secondary-background" aria-label={t`Suggested checks`}>
            <div className="flex items-center gap-2 border-b px-3 py-2">
              <SparklesIcon className="size-4" />
              <h3 className="text-sm font-bold">
                <Trans>Suggested checks</Trans>
              </h3>
              {left.length > 1 && (
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  className="ml-auto"
                  onClick={() => onAdd(left.map((proposal) => proposal.check))}
                >
                  <Trans>Add all {left.length}</Trans>
                </Button>
              )}
            </div>
            <ul className="divide-y divide-border/20">
              {left.map((proposal) => (
                <li key={proposal.title} className="flex items-start gap-3 px-3 py-2.5 text-sm">
                  <div className="min-w-0 flex-1">
                    <div className="font-medium wrap-break-word">{proposal.title}</div>
                    <div className="text-xs text-muted-foreground">{proposal.reason}</div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    aria-label={t`Add the check: ${proposal.title}`}
                    onClick={() => onAdd([proposal.check])}
                  >
                    <PlusIcon /> <Trans>Add</Trans>
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        );
      }}
    </Loaded>
  );
}
