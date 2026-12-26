import { useQuery } from "@tanstack/react-query";
import { useNavigate, useRouterState } from "@tanstack/react-router";
import { ChevronsUpDownIcon, GitBranchIcon, PlusIcon } from "lucide-react";
import { useState } from "react";

import { environmentOf, useEnvironment } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import { branchListOptions } from "@/shared/api";
import { Confirm, StatusDot } from "@/shared/kit";
import { useCommands } from "@/shared/lib/commands";
import { Button } from "@/shared/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/shared/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";

import { BranchCreate } from "./BranchCreate";

/** Sets the branch, and with it the environment, of every page of the project. */
export function BranchSwitch() {
  const { project, env, branch, isMain, path, allowed } = useEnvironment();
  const { data } = useQuery(branchListOptions({ path }));
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [leaving, setLeaving] = useState<string | null>(null);
  const navigate = useNavigate();
  const routeId = useRouterState({ select: (state) => state.matches.at(-1)?.routeId ?? "" });

  const go = (name: string) => {
    // A run or a session belongs to one environment, so the switch leads to the list.
    const detail = /\/(runs|notebooks)\/\$/.exec(routeId)?.[1];
    const search = { env: environmentOf(name) };
    if (detail)
      void navigate({ to: `/projects/$project/${detail}` as "/projects/$project/runs", params: { project }, search });
    else void navigate({ to: ".", params: true, search: (before: object) => ({ ...before, ...search }) } as never);
  };
  const choose = (name: string) => {
    setOpen(false);
    if (name === branch) return;
    const { key, base, files } = useFlowDocument.getState();
    if (key.startsWith(`${project}@`) && changedFiles(base, files).length) setLeaving(name);
    else go(name);
  };
  useCommands([
    { id: "branch:switch", title: "Switch branch", group: "Branch", run: () => setOpen(true) },
    {
      id: "branch:create",
      title: "Create branch",
      group: "Branch",
      run: () => setCreating(true),
      disabled: allowed("flow:write"),
    },
  ]);
  return (
    <>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            size="sm"
            aria-label={`Branch ${branch}, environment ${env}`}
            className="ml-2 max-w-64"
          >
            <GitBranchIcon />
            <span className="truncate font-mono text-[13px]">{branch}</span>
            <span className="hidden items-center gap-1.5 text-muted-foreground sm:flex">
              <StatusDot tone={isMain ? "success" : "info"} />
              {isMain ? "prod" : "dev"}
            </span>
            <ChevronsUpDownIcon className="opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-72 p-0" align="start">
          <Command>
            <CommandInput placeholder="Find a branch…" />
            <CommandList>
              <CommandEmpty>No branch found</CommandEmpty>
              <CommandGroup>
                {data?.branches.map((item) => (
                  <CommandItem
                    key={item.name}
                    value={item.name}
                    data-checked={item.name === branch}
                    onSelect={() => choose(item.name)}
                  >
                    <StatusDot tone={item.protected ? "success" : "info"} />
                    <span className="min-w-0 flex-1 truncate font-mono text-[13px]">{item.name}</span>
                    <span className="text-xs text-muted-foreground">
                      {item.protected ? "prod" : item.ahead ? `${item.ahead} ahead` : ""}
                    </span>
                  </CommandItem>
                ))}
              </CommandGroup>
              <CommandSeparator />
              <CommandGroup>
                <CommandItem
                  disabled={Boolean(allowed("flow:write"))}
                  onSelect={() => {
                    setOpen(false);
                    setCreating(true);
                  }}
                >
                  <PlusIcon /> Create branch
                </CommandItem>
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      <BranchCreate open={creating} onOpenChange={setCreating} />
      <Confirm
        open={leaving !== null}
        onOpenChange={() => setLeaving(null)}
        title="Leave the unsaved changes behind?"
        description={`The edits on ${branch} are not saved. Switching to ${leaving ?? ""} discards them.`}
        action="Discard and switch"
        destructive
        onConfirm={() => {
          useFlowDocument.getState().discard();
          if (leaving) go(leaving);
        }}
      />
    </>
  );
}
