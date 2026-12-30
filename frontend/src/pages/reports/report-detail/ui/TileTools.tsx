import {
  ClipboardCopyIcon,
  CopyIcon,
  EllipsisIcon,
  EyeIcon,
  EyeOffIcon,
  MoveIcon,
  PencilIcon,
  Trash2Icon,
} from "lucide-react";
import type { KeyboardEvent } from "react";

import { COLUMNS, type Place, type ReportItem } from "@/entities/report";
import { IconButton } from "@/shared/kit";
import { shortcutKeys } from "@/shared/lib/commands";
import { Button } from "@/shared/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";

/** What can be done with a tile. */
export type TileActions = {
  edit: () => void;
  duplicate: () => void;
  copy: () => void;
  remove: () => void;
  change: (change: Partial<ReportItem>) => void;
  /** Gives it another width, in columns. */
  widen: (width: number) => void;
};

const WIDTHS: [string, number][] = [
  ["A quarter", 3],
  ["A third", 4],
  ["Half", 6],
  ["Two thirds", 8],
  ["Whole row", COLUMNS],
];

type Props = {
  item: ReportItem;
  place: Place;
  name: string;
  /** Whether tiles can be moved. On a narrow page, they only follow each other. */
  movable: boolean;
  actions: TileActions;
  onKey: (event: KeyboardEvent) => void;
};

/** The tools of a tile, on its upper edge. They take no room from what it shows. */
export function TileTools({ item, place, name, movable, actions, onKey }: Props) {
  return (
    <div
      role="toolbar"
      aria-label={`Tools of ${name}`}
      className="flex items-center gap-0.5 rounded-lg border bg-popover p-0.5 shadow-xs"
    >
      {movable && (
        <Button
          variant="ghost"
          size="icon-xs"
          // The whole tile can be dragged with a mouse. A finger scrolls the page, and takes a tile by this.
          className="tile-grip cursor-grab touch-none active:cursor-grabbing"
          aria-label={`Move ${name}`}
          title="Drag to move. With the arrow keys it moves too, and with Shift they change its size"
          onKeyDown={onKey}
        >
          <MoveIcon />
        </Button>
      )}
      {item.type !== "text" && (
        <IconButton size="icon-xs" label={`Edit ${name}`} onClick={actions.edit}>
          <PencilIcon />
        </IconButton>
      )}
      <IconButton size="icon-xs" label={`Duplicate ${name}`} onClick={actions.duplicate}>
        <CopyIcon />
      </IconButton>
      <IconButton size="icon-xs" label={`Remove ${name}`} onClick={actions.remove}>
        <Trash2Icon />
      </IconButton>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-xs" aria-label={`More for ${name}`}>
            <EllipsisIcon />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => actions.change({ hide_title: !item.hide_title })}>
            {item.hide_title ? <EyeIcon /> : <EyeOffIcon />} {item.hide_title ? "Show the title" : "Hide the title"}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={actions.copy}>
            <ClipboardCopyIcon /> Copy for another report
            <DropdownMenuShortcut>{shortcutKeys("mod+c").join("")}</DropdownMenuShortcut>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">Width</DropdownMenuLabel>
          {WIDTHS.map(([label, width]) => (
            <DropdownMenuItem key={width} disabled={place.width === width} onSelect={() => actions.widen(width)}>
              {label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
