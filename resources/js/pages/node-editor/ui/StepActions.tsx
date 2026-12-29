import { cn } from "cn";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  BoxSelectIcon,
  ClipboardCopyIcon,
  CopyPlusIcon,
  PowerIcon,
  PowerOffIcon,
  Trash2Icon,
} from "lucide-react";
import { toast } from "sonner";

import { NOTE_COLORS } from "@/entities/flow";
import { plural } from "@/shared/lib/format";
import {
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "@/shared/ui/dropdown-menu";

import type { Steps } from "../model/use-steps";

const COLORS = ["", ...NOTE_COLORS];
export const paint = (color: string) => ({ background: color ? `var(--note-${color})` : undefined });

export const copySteps = (steps: Steps, indexes: number[]) => {
  void navigator.clipboard.writeText(steps.text(indexes));
  toast.success(`${plural(indexes.length, "step")} copied. Paste into the steps of any query`);
};

/** What can be done with one step or with several, as the entries of a menu. */
export function StepActions({
  steps,
  indexes,
  locked,
  onGroup,
}: {
  steps: Steps;
  indexes: number[];
  locked: boolean;
  /** Asks for the name of the group. */
  onGroup: (indexes: number[]) => void;
}) {
  const some = indexes.map((index) => steps.ops[index]);
  const off = some.every((op) => op?.enabled === false);
  const copy = (
    <DropdownMenuItem onSelect={() => copySteps(steps, indexes)}>
      <ClipboardCopyIcon /> Copy
    </DropdownMenuItem>
  );
  // On a protected branch a step can still be taken to another one.
  if (locked) return copy;
  return (
    <>
      {indexes.length > 1 && <DropdownMenuLabel>{plural(indexes.length, "step")}</DropdownMenuLabel>}
      <DropdownMenuItem onSelect={() => steps.set(indexes, { enabled: off ? undefined : false })}>
        {off ? <PowerIcon /> : <PowerOffIcon />} {off ? "Enable" : "Disable"}
      </DropdownMenuItem>
      <DropdownMenuItem onSelect={() => steps.duplicate(indexes)}>
        <CopyPlusIcon /> Duplicate
      </DropdownMenuItem>
      {copy}
      <DropdownMenuSeparator />
      <DropdownMenuItem disabled={Math.min(...indexes) === 0} onSelect={() => steps.shift(indexes, -1)}>
        <ArrowUpIcon /> Move up
      </DropdownMenuItem>
      <DropdownMenuItem
        disabled={Math.max(...indexes) === steps.ops.length - 1}
        onSelect={() => steps.shift(indexes, 1)}
      >
        <ArrowDownIcon /> Move down
      </DropdownMenuItem>
      <DropdownMenuSeparator />
      <DropdownMenuItem onSelect={() => onGroup(indexes)}>
        <BoxSelectIcon /> Group…
      </DropdownMenuItem>
      {some.some((op) => op?.group) && (
        <DropdownMenuItem onSelect={() => steps.set(indexes, { group: undefined })}>
          <BoxSelectIcon /> Ungroup
        </DropdownMenuItem>
      )}
      <DropdownMenuGroup className="flex gap-1 px-1.5 py-1" aria-label="Colour">
        {COLORS.map((color) => {
          const chosen = some.every((op) => (op?.color ?? "") === color);
          return (
            <DropdownMenuItem
              key={color}
              aria-label={color ? `Colour ${color}` : "No colour"}
              title={color || "No colour"}
              onSelect={() => steps.set(indexes, { color: color || undefined })}
              className="p-0.5"
            >
              <span
                style={paint(color)}
                className={cn(
                  "size-5 rounded-sm border bg-card",
                  chosen && "ring-2 ring-ring ring-offset-1 ring-offset-popover",
                )}
              />
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuGroup>
      <DropdownMenuSeparator />
      <DropdownMenuItem variant="destructive" onSelect={() => steps.remove(indexes)}>
        <Trash2Icon /> Remove
      </DropdownMenuItem>
    </>
  );
}
