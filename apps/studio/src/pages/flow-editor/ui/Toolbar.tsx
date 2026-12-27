import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Input } from "@datenstrecke/ui/components/input";
import { Separator } from "@datenstrecke/ui/components/separator";
import {
  ArrowDownIcon,
  ArrowRightIcon,
  PaletteIcon,
  Redo2Icon,
  SearchIcon,
  Undo2Icon,
  WandSparklesIcon,
  XIcon,
} from "lucide-react";
import type { Ref } from "react";

import type { FlowNode } from "@/entities/flow";
import { IconButton } from "@/shared/kit";

import type { Addition } from "../model/additions";
import { type Color, COLORS } from "../model/cards";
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
  onAdd: (choice: Addition) => void;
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
      <Line className="ml-2.5" />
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
      <IconButton
        label={props.vertical ? "Lay out left to right" : "Lay out top to bottom"}
        onClick={props.onDirection}
      >
        {props.vertical ? <ArrowRightIcon /> : <ArrowDownIcon />}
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
      <Line className="hidden @xl:block" />
      <div className="relative hidden @xl:block">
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
          placeholder="Name, column, type"
          aria-label="Search on the canvas"
          className="h-8 w-48 pl-8"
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
