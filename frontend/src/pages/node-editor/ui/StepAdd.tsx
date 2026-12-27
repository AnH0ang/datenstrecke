import { PlusIcon } from "lucide-react";
import { useState } from "react";

import { Button } from "@/shared/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/shared/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { type ColumnInfo, OP_GROUPS } from "@/widgets/node-form";

import type { Steps } from "../model/use-steps";

/** All ops with what they do. The new step comes after the open one. */
export function StepAdd({ steps, columns }: { steps: Steps; columns: ColumnInfo[] }) {
  const [open, setOpen] = useState(false);
  const behind = steps.at < steps.ops.length - 1 ? ` after ${steps.at + 1 || "the input"}` : "";
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="flex-1">
          <PlusIcon /> Add a step{behind}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-80 p-0" align="start">
        <Command>
          <CommandInput placeholder="Find a step…" />
          <CommandList>
            <CommandEmpty>No such step</CommandEmpty>
            {OP_GROUPS.map(([group, ops]) => (
              <CommandGroup key={group} heading={group}>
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
