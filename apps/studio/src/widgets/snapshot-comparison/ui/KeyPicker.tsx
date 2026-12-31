import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckIcon, ChevronDownIcon, KeyRoundIcon } from "lucide-react";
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

type Props = { columns: string[]; value: string[]; onChange: (keys: string[]) => void };

/** The columns that name a row together. Nothing is compared until the list closes. */
export function KeyPicker({ columns, value, onChange }: Props) {
  const [draft, setDraft] = useState<string[] | null>(null);
  const chosen = draft ?? value;
  const toggle = (name: string) =>
    setDraft(chosen.includes(name) ? chosen.filter((item) => item !== name) : [...chosen, name]);
  return (
    <Popover
      open={draft !== null}
      onOpenChange={(open) => {
        if (open) return setDraft(value);
        if (draft && draft.join("\n") !== value.join("\n")) onChange(draft);
        return setDraft(null);
      }}
    >
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" aria-label={t`Columns that name a row`} className="max-w-64 min-w-0">
          <KeyRoundIcon />
          <span className={value.length ? "truncate font-mono text-[0.8125rem]" : "text-muted-foreground"}>
            {value.join(", ") || t`Choose a key`}
          </span>
          <ChevronDownIcon className="opacity-60" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-64 p-0" align="start">
        <Command>
          <CommandInput placeholder={t`Search…`} />
          <CommandList>
            <CommandEmpty>
              <Trans>Nothing found</Trans>
            </CommandEmpty>
            <CommandGroup>
              {columns.map((name) => (
                <CommandItem key={name} value={name} onSelect={() => toggle(name)}>
                  <span className="truncate font-mono text-[0.8125rem]">{name}</span>
                  <CheckIcon className={chosen.includes(name) ? "ml-auto" : "ml-auto opacity-0"} />
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
