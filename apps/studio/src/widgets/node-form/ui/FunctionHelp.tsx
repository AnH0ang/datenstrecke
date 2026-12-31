import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { SquareFunctionIcon } from "lucide-react";
import { useState } from "react";

import { IconButton } from "@/shared/kit";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@datenstrecke/ui/components/command";
import { Popover, PopoverAnchor, PopoverContent } from "@datenstrecke/ui/components/popover";

import { FUNCTION_GROUPS, type SqlFunction } from "../model/functions";

export const Example = ({ of }: { of: SqlFunction }) => (
  <span className="block font-mono text-xs wrap-break-word">
    {of.example} <span className="text-muted-foreground">→</span> <span className="font-bold">{of.result}</span>
  </span>
);

/** Every function with what it does and an example. A choice writes it at the cursor. */
export function FunctionHelp({ onPick }: { onPick: (item: SqlFunction) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverAnchor asChild>
        <span className="absolute top-1.5 right-1.5">
          <IconButton
            type="button"
            size="icon-xs"
            label={t`Functions with examples`}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            <SquareFunctionIcon className="size-4" />
          </IconButton>
        </span>
      </PopoverAnchor>
      <PopoverContent
        className="w-md max-w-[calc(100vw-2rem)] p-0"
        align="end"
        // The cursor goes back to where the function was written.
        onCloseAutoFocus={(event) => event.preventDefault()}
      >
        <Command>
          <CommandInput placeholder={t`What do you want to compute?`} />
          <CommandList className="max-h-96">
            <CommandEmpty>
              <Trans>No such function</Trans>
            </CommandEmpty>
            {FUNCTION_GROUPS.map((group) => (
              <CommandGroup key={group.title} heading={group.title}>
                {group.about && <p className="px-2 pb-1 text-xs text-muted-foreground">{group.about}</p>}
                {group.functions.map((item) => (
                  <CommandItem
                    key={item.name}
                    value={`${item.name} ${item.hint}`}
                    onSelect={() => {
                      onPick(item);
                      setOpen(false);
                    }}
                  >
                    <span className="min-w-0 space-y-0.5">
                      <span className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-mono text-[0.8125rem] font-bold">{item.name}</span>
                        <span className="text-xs text-muted-foreground">{item.hint}</span>
                      </span>
                      <Example of={item} />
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
