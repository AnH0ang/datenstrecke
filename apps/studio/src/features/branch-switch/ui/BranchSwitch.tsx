import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useRouterState } from "@tanstack/react-router";
import { CheckIcon, ChevronsUpDownIcon, GitBranchIcon, PlusIcon } from "lucide-react";
import { useState } from "react";

import { environmentOf, useEnvironment } from "@/entities/environment";
import { branchListOptions } from "@/shared/api";
import { StatusDot } from "@/shared/kit";
import { useCommands } from "@/shared/lib/commands";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@datenstrecke/ui/components/command";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

import { BranchCreate } from "./BranchCreate";

/** Sets the branch, and with it the environment, of every page of the project. */
export function BranchSwitch() {
  const { project, env, branch, isMain, path, allowed } = useEnvironment();
  const { data } = useQuery(branchListOptions({ path }));
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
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
    if (name !== branch) go(name);
  };
  useCommands([
    { id: "branch:switch", title: t`Switch branch`, group: "Branch", run: () => setOpen(true) },
    {
      id: "branch:create",
      title: t`Create branch`,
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
            data-guide="branch"
            aria-label={t`Branch ${branch}, environment ${env}`}
            className="max-w-64 min-w-20 shrink"
          >
            <GitBranchIcon />
            <span className="truncate font-mono text-[0.8125rem]">{branch}</span>
            <span className="hidden items-center gap-1.5 text-muted-foreground sm:flex">
              <StatusDot tone={isMain ? "success" : "info"} />
              {isMain ? "prod" : "dev"}
            </span>
            <ChevronsUpDownIcon className="opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-72 p-0" align="start">
          <Command>
            <CommandInput placeholder={t`Find a branch…`} />
            <CommandList>
              <CommandEmpty>
                <Trans>No branch found</Trans>
              </CommandEmpty>
              <CommandGroup>
                {data?.branches.map((item) => (
                  <CommandItem key={item.name} value={item.name} onSelect={() => choose(item.name)}>
                    <StatusDot tone={item.protected ? "success" : "info"} />
                    <span className="truncate font-mono text-[0.8125rem]">{item.name}</span>
                    <span className="ml-auto text-xs text-muted-foreground">
                      {item.protected ? "prod" : item.ahead ? t`${item.ahead} ahead` : ""}
                    </span>
                    {item.name === branch && <CheckIcon />}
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
                  <PlusIcon /> <Trans>Create branch</Trans>
                </CommandItem>
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      <BranchCreate open={creating} onOpenChange={setCreating} />
    </>
  );
}
