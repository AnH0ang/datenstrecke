import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CheckIcon, ChevronDownIcon } from "lucide-react";
import { type ReactNode, useId, useState } from "react";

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

export type Option = { value: string; label?: string; hint?: string; icon?: ReactNode; disabled?: boolean };

type Props = {
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  /** Called when the list opens, for options that are looked up only then. */
  onOpen?: () => void;
  placeholder?: string;
  /** Allows a value that is not in the list. */
  free?: boolean;
  disabled?: boolean | undefined;
  invalid?: boolean | undefined;
  id?: string | undefined;
  /** Its name, where no label of a field points to it. */
  label?: string;
  className?: string;
  mono?: boolean;
};

export function Combobox({
  value,
  options,
  onChange,
  onOpen,
  placeholder = t`Choose…`,
  free,
  disabled,
  invalid,
  id,
  label,
  className,
  mono = true,
}: Props) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const [search, setSearch] = useState("");
  const current = options.find((option) => option.value === value);
  const pick = (next: string) => {
    onChange(next);
    setOpen(false);
    setSearch("");
  };
  const typed = search.trim();
  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) onOpen?.();
      }}
    >
      <PopoverTrigger asChild>
        <Button
          id={id}
          aria-label={label}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-invalid={invalid}
          disabled={disabled}
          className={cn(
            // A field to choose from. It stays flat like the other fields.
            "w-full min-w-0 shrink justify-between font-medium shadow-none hover:translate-x-0 hover:translate-y-0",
            mono && value && "font-mono text-[0.8125rem]",
            !value && "text-muted-foreground",
            className,
          )}
        >
          <span className="flex min-w-0 items-center gap-2">
            {current?.icon}
            <span className="truncate">{(current?.label ?? value) || placeholder}</span>
          </span>
          <ChevronDownIcon className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent id={listId} className="w-(--radix-popover-trigger-width) min-w-56 p-0" align="start">
        <Command>
          <CommandInput placeholder={t`Search…`} value={search} onValueChange={setSearch} />
          <CommandList>
            <CommandEmpty>{free && typed ? t`Press Enter to use it` : t`Nothing found`}</CommandEmpty>
            <CommandGroup>
              {options.map((option) => (
                <CommandItem
                  key={option.value}
                  value={`${option.value} ${option.label ?? ""}`}
                  disabled={option.disabled ?? false}
                  onSelect={() => pick(option.value)}
                >
                  {option.icon}
                  <span className={cn("truncate", mono && "font-mono text-[0.8125rem]")}>
                    {option.label ?? option.value}
                  </span>
                  {option.hint && (
                    <span className="ml-auto truncate pl-3 text-xs text-muted-foreground">{option.hint}</span>
                  )}
                  <CheckIcon
                    className={cn(option.hint ? "" : "ml-auto", option.value === value ? "opacity-100" : "opacity-0")}
                  />
                </CommandItem>
              ))}
              {free && typed && !options.some((option) => option.value === typed) && (
                <CommandItem value={typed} onSelect={() => pick(typed)}>
                  <Trans>
                    Use <span className="font-mono text-[0.8125rem]">{typed}</span>
                  </Trans>
                </CommandItem>
              )}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
