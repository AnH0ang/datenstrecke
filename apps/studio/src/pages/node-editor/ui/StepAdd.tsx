import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon } from "lucide-react";
import { useState } from "react";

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
import { type ColumnInfo, OP_GROUP_TITLES, OP_GROUPS } from "@/widgets/node-form";

import type { Steps } from "../model/use-steps";

/** All ops with what they do. The new step comes after the open one. */
export function StepAdd({ steps, columns }: { steps: Steps; columns: ColumnInfo[] }) {
  const [open, setOpen] = useState(false);
  const behind = steps.at < steps.ops.length - 1;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="flex-1">
          <PlusIcon />{" "}
          {!behind ? t`Add a step` : steps.at < 0 ? t`Add a step after the input` : t`Add a step after ${steps.at + 1}`}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-80 p-0" align="start">
        <Command>
          <CommandInput placeholder={t`Find a step…`} />
          <CommandList>
            <CommandEmpty>
              <Trans>No such step</Trans>
            </CommandEmpty>
            {OP_GROUPS.map(([group, ops]) => (
              <CommandGroup key={group} heading={OP_GROUP_TITLES[group] ?? group}>
                {ops.map(([key, info]) => (
                  <CommandItem
                    key={key}
                    value={`${info.title} ${key} ${info.hint}`}
                    onSelect={() => {
                      steps.insert({ [key]: info.start(columns) });
                      setOpen(false);
                    }}
                  >
                    <span>
                      <span className="block">{info.title}</span>
                      <span className="block text-xs text-muted-foreground">{info.hint}</span>
                    </span>
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
