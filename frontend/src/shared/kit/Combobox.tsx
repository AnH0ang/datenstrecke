import { cn } from "cn";
import { ChevronsUpDownIcon } from "lucide-react";
import { type ReactNode, useId, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/shared/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";

export type Option = { value: string; label?: string; hint?: string; icon?: ReactNode; disabled?: boolean };

type Props = {
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  placeholder?: string;
  /** Allows a value that is not in the list. */
  free?: boolean;
  disabled?: boolean | undefined;
  invalid?: boolean | undefined;
  id?: string | undefined;
  className?: string;
  mono?: boolean;
};

export function Combobox({
  value,
  options,
  onChange,
  placeholder = "Choose…",
  free,
  disabled,
  invalid,
  id,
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
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-invalid={invalid}
          disabled={disabled}
          className={cn(
            // Underlined like a select, because it is one.
            "w-full min-w-0 shrink justify-between border-transparent border-b-input px-0 text-sm font-normal tracking-normal normal-case hover:bg-transparent aria-expanded:bg-transparent aria-invalid:border-transparent aria-invalid:border-b-destructive aria-invalid:ring-0 dark:hover:bg-transparent dark:aria-invalid:border-transparent dark:aria-invalid:border-b-destructive/50",
            mono && "font-mono text-[13px]",
            !value && "text-muted-foreground",
            className,
          )}
        >
          <span className="flex min-w-0 items-center gap-2">
            {current?.icon}
            <span className="truncate">{(current?.label ?? value) || placeholder}</span>
          </span>
          <ChevronsUpDownIcon className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent id={listId} className="w-(--radix-popover-trigger-width) min-w-56 p-0" align="start">
        <Command>
          <CommandInput placeholder="Search…" value={search} onValueChange={setSearch} />
          <CommandList>
            <CommandEmpty>{free && typed ? "Press Enter to use it" : "Nothing found"}</CommandEmpty>
            <CommandGroup>
              {options.map((option) => (
                <CommandItem
                  key={option.value}
                  value={`${option.value} ${option.label ?? ""}`}
                  disabled={option.disabled ?? false}
                  data-checked={option.value === value}
                  onSelect={() => pick(option.value)}
                >
                  {option.icon}
                  <span className={cn("min-w-0 flex-1 truncate", mono && "font-mono text-[13px]")}>
                    {option.label ?? option.value}
                  </span>
                  {option.hint && <span className="truncate pl-3 text-xs text-muted-foreground">{option.hint}</span>}
                </CommandItem>
              ))}
              {free && typed && !options.some((option) => option.value === typed) && (
                <CommandItem value={typed} onSelect={() => pick(typed)}>
                  Use <span className="font-mono text-[13px]">{typed}</span>
                </CommandItem>
              )}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
