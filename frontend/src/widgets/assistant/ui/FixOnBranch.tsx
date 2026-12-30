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
} from "@/shared/ui/dropdown-menu";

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
    hand({ project, env, text: `This is the branch \`${branch}\`. Fix it here.`, goesOn: true });
    void navigate({ to: "/projects/$project", params: { project }, search: { env, ...(step && { node: step }) } });
  };
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border bg-card p-3 text-sm shadow-xs">
      main is read-only.
      {blocked ? (
        <ActionButton size="xs" blocked={blocked}>
          <GitBranchIcon /> Fix it on a branch
        </ActionButton>
      ) : (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <ActionButton size="xs">
              <GitBranchIcon /> Fix it on a branch
            </ActionButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="max-h-72 w-64">
            <DropdownMenuItem onSelect={() => setCreating(true)}>
              <PlusIcon /> New branch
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
