import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { KeyboardIcon, PlugIcon, PlusIcon } from "lucide-react";
import { type KeyboardEvent, useState } from "react";

import { type FlowNode, NodeTile, useFlowGraph, usePlugins } from "@/entities/flow";
import { ActionButton } from "@/shared/kit";
import { Command, CommandInput, CommandItem, CommandList } from "@datenstrecke/ui/components/command";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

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
  choice === "dataset" || choice === "table" ? (
    <span className="on-bright inline-flex size-7 shrink-0 items-center justify-center rounded-sm border bg-pop-lime">
      {choice === "dataset" ? (
        <PlugIcon className="size-4 text-foreground!" />
      ) : (
        <KeyboardIcon className="size-4 text-foreground!" />
      )}
    </span>
  ) : (
    <NodeTile type={choice} />
  );

/**
 * What to add. It starts with the choices that are likeliest to come next, best first, and shows one family at a time,
 * so that it does not grow with the number of transforms. A text searches all of them, also by what they are for.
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
  const graph = useFlowGraph();
  const plugins = usePlugins();
  const choices = additionsAfter(everything ? undefined : source, plugins);
  const suggested = suggestionsFor(source, choices, graph);
  const reasons = new Map(suggested.map((item) => [item.choice, item.reason]));
  const tabs =
    choices.length > SHORT
      ? [
          { title: t`Suggested`, choices: suggested.map((item) => item.choice) },
          ...familiesOf(choices).map((item) => ({ title: FAMILIES[item.family], choices: item.choices })),
        ]
      : [];
  const typed = text.trim();
  // A short list has no tabs, but the likeliest choice still comes first.
  const all = [...new Set([...suggested.map((item) => item.choice), ...choices])];
  const shown = typed ? additionsFind(choices, typed) : (tabs[tab]?.choices ?? all);
  // The arrows to the sides move the cursor in a text. Without one they are free.
  const turn = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step || text || !tabs.length) return;
    event.preventDefault();
    setTab((tab + step + tabs.length) % tabs.length);
  };
  return (
    <Command shouldFilter={false} label={t`What to add`} onKeyDown={turn}>
      <CommandInput
        placeholder={source ? t`What happens to ${source.name}?` : t`What do you want to add?`}
        value={text}
        onValueChange={setText}
        autoFocus
      />
      {tabs.length > 0 && !typed && (
        <div role="tablist" aria-label={t`Kinds of transforms`} className="flex flex-wrap gap-1 border-b px-2 py-1.5">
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
            <span className="min-w-0 flex-1">
              <span className="flex items-baseline justify-between gap-3">
                <span className="font-mono text-[0.8125rem] font-bold">{choice}</span>
                {!typed && tab === 0 && reasons.get(choice) && (
                  <span
                    className="truncate text-xs text-muted-foreground"
                    title={t`How often this project has done that before`}
                  >
                    {reasons.get(choice)}
                  </span>
                )}
              </span>
              <span className="block truncate text-xs text-muted-foreground">{additionLabel(choice)}</span>
            </span>
          </CommandItem>
        ))}
        {shown.length === 0 && (
          <p className="px-2 py-4 text-center text-sm text-muted-foreground">
            {typed ? t`Nothing here does “${typed}”` : t`No transform can read this dataset`}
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
    <ActionButton size="sm" variant="outline" blocked={locked}>
      <PlusIcon /> <Trans context="toolbar">Add</Trans>
    </ActionButton>
  );
  if (locked) return button;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{button}</PopoverTrigger>
      <PopoverContent side="top" sideOffset={16} className="w-96 p-0" aria-label={t`Add to the flow`}>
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
