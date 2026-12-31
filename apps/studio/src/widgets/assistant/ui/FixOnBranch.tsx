import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useNavigate } from "@tanstack/react-router";
import { GitBranchIcon, PlusIcon } from "lucide-react";
import { useState } from "react";

import { environmentOf, useEnvironment } from "@/entities/environment";
import { BranchCreate } from "@/features/branch-switch";
import { useHandover } from "@/features/run-explain";
import { ActionButton } from "@/shared/kit";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

/** Under the explanation of a failed build of `main`, which nobody can edit: where the fix goes. */
export function FixOnBranch({ step, branches }: { step: string; branches: string[] }) {
  const { project, allowed } = useEnvironment();
  const navigate = useNavigate();
  const hand = useHandover((state) => state.hand);
  const [creating, setCreating] = useState(false);
  const blocked = allowed("flow:write");
  /** The chat is that of the project, so it goes on there. */
  const goOn = (branch: string) => {
    const env = environmentOf(branch);
    hand({ project, env, text: t`This is the branch \`${branch}\`. Fix it here.`, goesOn: true });
    void navigate({ to: "/projects/$project", params: { project }, search: { env, ...(step && { node: step }) } });
  };
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border bg-card p-3 text-sm shadow-xs">
      <Trans>main is read-only.</Trans>
      {blocked ? (
        <ActionButton size="xs" blocked={blocked}>
          <GitBranchIcon /> <Trans>Fix it on a branch</Trans>
        </ActionButton>
      ) : (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <ActionButton size="xs">
              <GitBranchIcon /> <Trans>Fix it on a branch</Trans>
            </ActionButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="max-h-72 w-64">
            <DropdownMenuItem onSelect={() => setCreating(true)}>
              <PlusIcon /> <Trans>New branch</Trans>
            </DropdownMenuItem>
            {branches.length > 0 && <DropdownMenuSeparator />}
            {branches.map((branch) => (
              <DropdownMenuItem key={branch} onSelect={() => goOn(branch)}>
                <GitBranchIcon /> <span className="truncate font-mono text-[0.8125rem]">{branch}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
      <BranchCreate
        open={creating}
        onOpenChange={setCreating}
        suggestion={step ? `fix-${step.replaceAll("_", "-")}` : "fix-build"}
        onCreated={goOn}
      />
    </div>
  );
}
