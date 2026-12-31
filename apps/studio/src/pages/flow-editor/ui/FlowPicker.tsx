import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckIcon, ChevronsUpDownIcon, PlusIcon } from "lucide-react";
import { useState } from "react";

import { flowName } from "@/entities/flow";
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

type Props = {
  /** The files of the flows, and the one that is open. Empty stands for all of them. */
  files: string[];
  value: string;
  locked: string | undefined;
  onChange: (file: string) => void;
  onNew: () => void;
};

const nameOf = (file: string) => (file ? flowName(file) : t`All flows`);

/** Says which flow the canvas shows, and goes to another one. It looks like the switch of the branch beside it. */
export function FlowPicker({ files, value, locked, onChange, onNew }: Props) {
  const [open, setOpen] = useState(false);
  const pick = (run: () => void) => () => {
    setOpen(false);
    run();
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          aria-label={value ? t`Flow ${nameOf(value)}` : nameOf(value)}
          className="max-w-56 min-w-20 shrink"
        >
          <span className="truncate">{nameOf(value)}</span>
          <ChevronsUpDownIcon className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-64 p-0" align="start">
        <Command>
          <CommandInput placeholder={t`Find a flow…`} />
          <CommandList>
            <CommandEmpty>
              <Trans>No flow found</Trans>
            </CommandEmpty>
            <CommandGroup>
              {["", ...files].map((file) => (
                <CommandItem key={file} value={file || nameOf(file)} onSelect={pick(() => onChange(file))}>
                  <span className="truncate">{nameOf(file)}</span>
                  {file === value && <CheckIcon className="ml-auto" />}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup>
              <CommandItem disabled={Boolean(locked)} title={locked} onSelect={pick(onNew)}>
                <PlusIcon /> <Trans>New flow</Trans>
              </CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
