import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckIcon, ChevronDownIcon, UserIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { usePeople } from "@/entities/person";
import {
  errorText,
  inboxListQueryKey,
  runAssignMutation,
  runGetQueryKey,
  type RunGetOutput,
  runSettleMutation,
} from "@/shared/api";
import { ActionButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@datenstrecke/ui/components/command";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

type Props = { run: RunGetOutput; problem: NonNullable<RunGetOutput["problem"]> };

/** Who looks after a build that goes on failing in prod. It stays theirs until the build works again. */
export function AssigneePicker({ run, problem }: Props) {
  const { project, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const path = { project, run: run.id };
  const people = usePeople(project, (person) => person.can_see_runs, open);
  const settings = {
    onSuccess: async () => {
      setOpen(false);
      await Promise.all([
        client.invalidateQueries({ queryKey: runGetQueryKey({ path, query }) }),
        client.invalidateQueries({ queryKey: inboxListQueryKey() }),
      ]);
    },
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const assign = useMutation({ ...runAssignMutation(), ...settings });
  const settle = useMutation({ ...runSettleMutation(), ...settings });
  const pick = (assignee: string | null) => assign.mutate({ path, query, body: { assignee } });
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <ActionButton
          variant="outline"
          blocked={allowed("flow:run")}
          disabled={assign.isPending || settle.isPending}
          aria-label={t`Who looks after this failure`}
        >
          <UserIcon />
          {problem.assignee || t`Nobody looks after it`}
          <ChevronDownIcon className="opacity-50" />
        </ActionButton>
      </PopoverTrigger>
      <PopoverContent className="w-72 p-0" align="end">
        <Command>
          <CommandInput placeholder={t`Search…`} />
          <CommandList>
            <CommandEmpty>{t`Nothing found`}</CommandEmpty>
            <CommandGroup heading={t`Looks after it until the build works again`}>
              {people.map((person) => (
                <CommandItem
                  key={person.value}
                  value={`${person.value} ${person.label ?? ""}`}
                  onSelect={() => pick(person.value)}
                >
                  <span className="truncate">{person.label}</span>
                  <span className="ml-auto truncate pl-3 text-xs text-muted-foreground">{person.hint}</span>
                  {person.value === problem.assignee_id && <CheckIcon />}
                </CommandItem>
              ))}
              {problem.assignee_id && (
                <CommandItem value="nobody" onSelect={() => pick(null)}>
                  <Trans>Nobody</Trans>
                </CommandItem>
              )}
            </CommandGroup>
          </CommandList>
        </Command>
        {/* Not in the list, where Enter would choose it as long as nobody else is found. */}
        <div className="border-t p-1">
          <Button
            variant="ghost"
            size="sm"
            className="w-full justify-start"
            disabled={settle.isPending}
            onClick={() => settle.mutate({ path, query })}
          >
            <CheckIcon /> <Trans>This failure is done with</Trans>
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
