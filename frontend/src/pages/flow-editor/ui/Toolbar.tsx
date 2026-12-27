import {
  ArrowDownIcon,
  ArrowRightIcon,
  EyeIcon,
  FileTextIcon,
  FoldHorizontalIcon,
  ImageDownIcon,
  MoreHorizontalIcon,
  PaletteIcon,
  Redo2Icon,
  ReplaceIcon,
  SearchIcon,
  StickyNoteIcon,
  Undo2Icon,
  UnfoldHorizontalIcon,
  WandSparklesIcon,
  XIcon,
} from "lucide-react";
import type { Ref } from "react";

import type { FlowNode } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { Input } from "@/shared/ui/input";
import { Separator } from "@/shared/ui/separator";

import type { Addition } from "../model/additions";
import { type Color, COLORS } from "../model/cards";
import { EXPORTS, type Export } from "../model/export";
import { AddButton } from "./AddPicker";

type Props = {
  locked: string | undefined;
  /** The dataset that a new transform would read. */
  source: FlowNode | undefined;
  canUndo: boolean;
  canRedo: boolean;
  color: Color;
  vertical: boolean;
  filter: string;
  searchRef: Ref<HTMLInputElement>;
  /** Whether there are groups to collapse, whether some are, and how many nodes are hidden. */
  groups: boolean;
  collapsed: boolean;
  hidden: number;
  onAdd: (choice: Addition) => void;
  onNote: () => void;
  onReplace: () => void;
  onCollapse: () => void;
  onExpand: () => void;
  onUnhide: () => void;
  onExport: (kind: Export) => void;
  onUndo: () => void;
  onRedo: () => void;
  onTidy: () => void;
  onColor: (color: Color) => void;
  onDirection: () => void;
  onFilter: (text: string) => void;
};

const Line = ({ className = "" }) => <Separator orientation="vertical" className={`mx-1.5 h-5! ${className}`} />;

/** Floats at the bottom centre of the canvas. */
export function Toolbar(props: Props) {
  const { locked, color } = props;
  return (
    <div
      className="flex items-center gap-0.5 rounded-xl border bg-popover p-2 shadow-md"
      role="toolbar"
      aria-label="Canvas"
    >
      <AddButton source={props.source} locked={locked} onPick={props.onAdd} />
      {/* The shadow of the button takes some of the space. */}
      <span className="w-1.5" />
      {/* On a narrow canvas it is in the menus and in the command bar. */}
      <span className="hidden @xl:contents">
        <IconButton label="Add a note" blocked={locked} onClick={props.onNote}>
          <StickyNoteIcon />
        </IconButton>
      </span>
      <Line />
      <IconButton label="Undo" onClick={props.onUndo} disabled={!props.canUndo}>
        <Undo2Icon />
      </IconButton>
      <IconButton label="Redo" onClick={props.onRedo} disabled={!props.canRedo}>
        <Redo2Icon />
      </IconButton>
      <Line />
      <IconButton label="Tidy up" onClick={props.onTidy}>
        <WandSparklesIcon />
      </IconButton>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <span>
            <IconButton label={`Colour by: ${COLORS[color]}`} variant={color === "status" ? "ghost" : "secondary"}>
              <PaletteIcon />
            </IconButton>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top">
          <DropdownMenuLabel className="text-xs text-muted-foreground">Colour by</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={color} onValueChange={(value) => props.onColor(value as Color)}>
            {Object.entries(COLORS).map(([key, label]) => (
              <DropdownMenuRadioItem key={key} value={key}>
                {label}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <span>
            <IconButton label="More" variant={props.collapsed || props.hidden ? "secondary" : "ghost"}>
              <MoreHorizontalIcon />
            </IconButton>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top" className="w-72">
          <DropdownMenuItem disabled={Boolean(locked)} title={locked} onSelect={props.onReplace}>
            <ReplaceIcon /> Find and replace a column
            <DropdownMenuShortcut>R</DropdownMenuShortcut>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={props.onDirection}>
            {props.vertical ? <ArrowRightIcon /> : <ArrowDownIcon />}
            {props.vertical ? "Lay out left to right" : "Lay out top to bottom"}
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.groups} onSelect={props.onCollapse}>
            <FoldHorizontalIcon /> Collapse all groups
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.collapsed} onSelect={props.onExpand}>
            <UnfoldHorizontalIcon /> Expand all groups
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.hidden} onSelect={props.onUnhide}>
            <EyeIcon /> Show what is hidden
            {props.hidden > 0 && <DropdownMenuShortcut>{props.hidden}</DropdownMenuShortcut>}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">Export</DropdownMenuLabel>
          {Object.entries(EXPORTS).map(([kind, label]) => (
            <DropdownMenuItem key={kind} onSelect={() => props.onExport(kind as Export)}>
              {kind === "html" ? <FileTextIcon /> : <ImageDownIcon />} {label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <Line className="hidden @3xl:block" />
      <div className="relative hidden @3xl:block">
        <SearchIcon className="absolute top-2 left-2 size-4 text-muted-foreground" />
        <Input
          ref={props.searchRef}
          value={props.filter}
          onChange={(event) => props.onFilter(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Escape") return;
            props.onFilter("");
            event.currentTarget.blur();
          }}
          placeholder="Name or column"
          aria-label="Search on the canvas"
          className="h-8 w-40 pl-8"
        />
        {props.filter && (
          <button
            type="button"
            aria-label="Clear the search"
            className="absolute top-2 right-2 text-muted-foreground"
            onClick={() => props.onFilter("")}
          >
            <XIcon className="size-4" />
          </button>
        )}
      </div>
    </div>
  );
}
