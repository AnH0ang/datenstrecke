import { Command, CommandInput, CommandItem, CommandList } from "@datenstrecke/ui/components/command";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { cn } from "cn";
import { PlugIcon, PlusIcon } from "lucide-react";
import { type KeyboardEvent, useState } from "react";

import { type FlowNode, NodeTile } from "@/entities/flow";
import { ActionButton } from "@/shared/kit";

import {
  type Addition,
  additionLabel,
  additionsAfter,
  additionsFind,
  FAMILIES,
  familiesOf,
  suggestionsFor,
} from "../model/additions";

/** A list of this length is read at a glance. Only a longer one is divided. */
const SHORT = 5;

const Tile = ({ choice }: { choice: Addition }) =>
  choice === "dataset" ? (
    <span className="on-bright inline-flex size-7 shrink-0 items-center justify-center rounded-sm border bg-pop-lime">
      <PlugIcon className="size-4 text-foreground!" />
    </span>
  ) : (
    <NodeTile type={choice} />
  );

/**
 * What to add. It starts with the few choices that usually come next and shows one family at a time, so that it does
 * not grow with the number of transforms. A text searches all of them, also by what they are for.
 */
export function AddPicker({
  source,
  everything = false,
  onPick,
}: {
  /** The dataset that a new transform reads. */
  source: FlowNode | undefined;
  /** Offer also what does not read the dataset. */
  everything?: boolean;
  onPick: (choice: Addition) => void;
}) {
  const [text, setText] = useState("");
  const [tab, setTab] = useState(0);
  const choices = additionsAfter(everything ? undefined : source);
  const tabs =
    choices.length > SHORT
      ? [
          { title: "Suggested", choices: suggestionsFor(source, choices) },
          ...familiesOf(choices).map((item) => ({ title: FAMILIES[item.family], choices: item.choices })),
        ]
      : [];
  const typed = text.trim();
  const shown = typed ? additionsFind(choices, typed) : (tabs[tab]?.choices ?? choices);
  // The arrows to the sides move the cursor in a text. Without one they are free.
  const turn = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step || text || !tabs.length) return;
    event.preventDefault();
    setTab((tab + step + tabs.length) % tabs.length);
  };
  return (
    <Command shouldFilter={false} label="What to add" onKeyDown={turn}>
      <CommandInput
        placeholder={source ? `What happens to ${source.name}?` : "What do you want to add?"}
        value={text}
        onValueChange={setText}
        autoFocus
      />
      {tabs.length > 0 && !typed && (
        <div role="tablist" aria-label="Kinds of transforms" className="flex gap-1 border-b px-2 py-1.5">
          {tabs.map((item, index) => (
            <button
              key={item.title}
              type="button"
              role="tab"
              aria-selected={index === tab}
              className={cn(
                "rounded-sm border px-2 py-0.5 text-xs font-bold",
                index === tab
                  ? "on-main border-border"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
              // The focus stays in the field, so that a text can be typed at any time.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => setTab(index)}
            >
              {item.title}
            </button>
          ))}
        </div>
      )}
      <CommandList className="p-1">
        {shown.map((choice) => (
          <CommandItem key={choice} value={choice} onSelect={() => onPick(choice)}>
            <Tile choice={choice} />
            <span className="min-w-0">
              <span className="block font-mono text-[13px] font-bold">{choice}</span>
              <span className="block truncate text-xs text-muted-foreground">{additionLabel(choice)}</span>
            </span>
          </CommandItem>
        ))}
        {shown.length === 0 && (
          <p className="px-2 py-4 text-center text-sm text-muted-foreground">
            {typed ? `Nothing here does “${typed}”` : "No transform can read this dataset"}
          </p>
        )}
      </CommandList>
    </Command>
  );
}

/** The picker from a button of the toolbar, where a dataset can be added as well. */
export function AddButton({
  source,
  locked,
  onPick,
}: {
  source: FlowNode | undefined;
  locked: string | undefined;
  onPick: (choice: Addition) => void;
}) {
  const [open, setOpen] = useState(false);
  const button = (
    <ActionButton size="sm" blocked={locked}>
      <PlusIcon /> Add
    </ActionButton>
  );
  if (locked) return button;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{button}</PopoverTrigger>
      <PopoverContent side="top" sideOffset={16} className="w-80 p-0" aria-label="Add to the flow">
        <AddPicker
          source={source}
          everything
          onPick={(choice) => {
            setOpen(false);
            onPick(choice);
          }}
        />
      </PopoverContent>
    </Popover>
  );
}
