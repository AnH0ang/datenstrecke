import { plural, t } from "@lingui/core/macro";
import { cn } from "cn";
import { CheckIcon, EllipsisIcon, PowerIcon, PowerOffIcon } from "lucide-react";
import { useState } from "react";

import { NOTE_COLORS } from "@/entities/flow";
import { IconButton, SortableGrip, SortableRow } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { badgeVariants } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@datenstrecke/ui/components/dropdown-menu";
import { opSummary, opTitle } from "@/widgets/node-form";

import type { Steps } from "../model/use-steps";
import { MenuAt, type Place } from "./MenuAt";
import { paint, StepActions } from "./StepActions";

/** One step of the list: what it does, what somebody wrote about it, and the menu with everything else. */
export function StepCard({
  steps,
  index,
  columns,
  broken,
  locked,
  onGroup,
}: {
  steps: Steps;
  index: number;
  /** How many columns there are after it. */
  columns: number;
  broken: boolean;
  locked: boolean;
  onGroup: (indexes: number[]) => void;
}) {
  const [menu, setMenu] = useState(false);
  const [pointer, setPointer] = useState<Place | null>(null);
  const op = steps.ops[index] ?? {};
  const off = op.enabled === false;
  const picked = steps.picked.includes(index);
  const color = NOTE_COLORS.find((name) => name === op.color);
  const state = off
    ? t`disabled`
    : broken
      ? t`error`
      : columns
        ? plural(columns, { one: "# column", other: "# columns" })
        : "";
  const actions = <StepActions steps={steps} indexes={steps.meant(index)} locked={locked} onGroup={onGroup} />;
  return (
    <SortableRow id={steps.ids[index] ?? index} disabled={locked} className="group/step">
      <div
        data-current={steps.at === index || undefined}
        onContextMenu={(event) => {
          event.preventDefault();
          // Below the pointer, or letting go of the button would already choose an entry.
          setPointer({ left: event.clientX, top: event.clientY, width: 0, height: 0 });
        }}
        className={cn(
          "relative flex rounded-lg border bg-card text-sm hover:bg-accent data-current:shadow-sm data-current:on-main",
          off && "hatched border-dashed",
          picked && "ring-2 ring-ring ring-offset-2 ring-offset-background",
        )}
      >
        <span
          style={paint(color ?? "")}
          className={cn("flex w-5 shrink-0 justify-center rounded-l-sm pt-3", color && "on-bright border-r")}
        >
          {!locked && <SortableGrip label={t`Move step ${index + 1}`} className="h-5 w-4" />}
        </span>
        <button
          type="button"
          role="checkbox"
          aria-checked={picked}
          aria-label={t`Pick step ${index + 1}`}
          title={t`Pick it, to change several steps at once`}
          onClick={() => steps.open(index, { metaKey: true, ctrlKey: false, shiftKey: false })}
          className={cn(
            badgeVariants({ variant: picked ? "default" : broken && !off ? "destructive" : "secondary" }),
            "mt-3 ml-1.5 h-5 min-w-7 self-start tabular-nums outline-none",
          )}
        >
          {picked ? <CheckIcon strokeWidth={4} /> : index + 1}
        </button>
        <button
          type="button"
          aria-current={steps.at === index}
          data-step={index}
          onClick={(event) => steps.open(index, event)}
          className="min-w-0 flex-1 rounded-r-lg py-3 pr-3 pl-2.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="flex items-baseline justify-between gap-2">
            <span className={cn("truncate font-bold", off && "text-muted-foreground line-through")}>{opTitle(op)}</span>
            <span className="shrink-0 text-xs text-muted-foreground group-focus-within/step:invisible group-hover/step:invisible">
              {state}
            </span>
          </span>
          <span className="block truncate font-mono text-xs text-muted-foreground">{opSummary(op)}</span>
          {op.comment ? (
            <span className="mt-1 line-clamp-3 text-xs whitespace-pre-line">{textOf(op.comment)}</span>
          ) : null}
        </button>
        <div
          className={cn(
            "absolute top-1.5 right-1.5 flex opacity-0 group-focus-within/step:opacity-100 group-hover/step:opacity-100",
            menu && "opacity-100",
          )}
        >
          {!locked && (
            <IconButton
              size="icon-xs"
              label={off ? t`Enable the step` : t`Disable the step`}
              onClick={() => steps.set([index], { enabled: off ? undefined : false })}
            >
              {off ? <PowerIcon /> : <PowerOffIcon />}
            </IconButton>
          )}
          <DropdownMenu open={menu} onOpenChange={setMenu}>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-xs" aria-label={t`More for step ${index + 1}`}>
                <EllipsisIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="min-w-44">
              {actions}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
      {pointer && (
        <MenuAt at={pointer} onClose={() => setPointer(null)}>
          {actions}
        </MenuAt>
      )}
    </SortableRow>
  );
}
