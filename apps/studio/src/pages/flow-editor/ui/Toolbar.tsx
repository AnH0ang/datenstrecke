import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  ArrowDownIcon,
  ArrowRightIcon,
  EyeIcon,
  FileTextIcon,
  FoldHorizontalIcon,
  ImageDownIcon,
  MoreHorizontalIcon,
  PaletteIcon,
  PlayIcon,
  Redo2Icon,
  ReplaceIcon,
  SearchIcon,
  StickyNoteIcon,
  Undo2Icon,
  UnfoldHorizontalIcon,
  WandSparklesIcon,
} from "lucide-react";
import type { Ref } from "react";

import type { FlowNode } from "@/entities/flow";
import { ActionButton, IconButton } from "@/shared/kit";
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
} from "@datenstrecke/ui/components/dropdown-menu";
import { Separator } from "@datenstrecke/ui/components/separator";

import type { Addition } from "../model/additions";
import { type Color, COLORS } from "../model/cards";
import { EXPORTS, type Export } from "../model/export";
import { AddButton } from "./AddPicker";
import { FindField } from "./FindField";

type Props = {
  locked: string | undefined;
  /** The dataset that a new transform would read. */
  source: FlowNode | undefined;
  canUndo: boolean;
  canRedo: boolean;
  color: Color;
  vertical: boolean;
  /** The search on the canvas. Its filters and its hits have a bar of their own. */
  find: {
    text: string;
    onText: (text: string) => void;
    onOpen: () => void;
    onStep: (by: 1 | -1) => void;
    onClose: () => void;
  };
  searchRef: Ref<HTMLInputElement>;
  /** Whether there are groups to collapse, whether some are, and how many nodes are hidden. */
  groups: boolean;
  collapsed: boolean;
  hidden: number;
  /** Why this person may not start a build. */
  buildBlocked: string | undefined;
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
  onBuild: () => void;
};

const Line = ({ className = "" }) => <Separator orientation="vertical" className={`mx-1.5 h-5! ${className}`} />;

/** Floats at the bottom centre of the canvas. */
export function Toolbar(props: Props) {
  const { locked, color } = props;
  return (
    <div
      className="flex max-w-full items-center gap-0.5 rounded-xl border bg-popover p-2 shadow-md"
      role="toolbar"
      aria-label={t`Canvas`}
    >
      <AddButton source={props.source} locked={locked} onPick={props.onAdd} />
      {/* The shadow of the button takes some of the space. */}
      <span className="w-1.5 shrink-0" />
      {/* On a narrow canvas it is in the menus and in the command bar. */}
      <span className="hidden @xl:contents">
        <IconButton label={t`Add a note`} blocked={locked} onClick={props.onNote}>
          <StickyNoteIcon />
        </IconButton>
      </span>
      <Line />
      <IconButton label={t`Undo`} onClick={props.onUndo} disabled={!props.canUndo}>
        <Undo2Icon />
      </IconButton>
      <IconButton label={t`Redo`} onClick={props.onRedo} disabled={!props.canRedo}>
        <Redo2Icon />
      </IconButton>
      <Line />
      <span className="hidden @md:contents">
        <IconButton label={t`Tidy up`} onClick={props.onTidy}>
          <WandSparklesIcon />
        </IconButton>
      </span>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <span>
            <IconButton label={t`Colour by: ${COLORS[color]}`} variant={color === "status" ? "ghost" : "secondary"}>
              <PaletteIcon />
            </IconButton>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top">
          <DropdownMenuLabel className="text-xs text-muted-foreground">
            <Trans>Colour by</Trans>
          </DropdownMenuLabel>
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
            <IconButton label={t`More`} variant={props.collapsed || props.hidden ? "secondary" : "ghost"}>
              <MoreHorizontalIcon />
            </IconButton>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="top" className="w-72">
          <DropdownMenuItem disabled={Boolean(locked)} title={locked} onSelect={props.onReplace}>
            <ReplaceIcon />{" "}
            <Trans>
              Find and replace a column
              <DropdownMenuShortcut>R</DropdownMenuShortcut>
            </Trans>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={props.onDirection}>
            {props.vertical ? <ArrowRightIcon /> : <ArrowDownIcon />}
            {props.vertical ? t`Lay out left to right` : t`Lay out top to bottom`}
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.groups} onSelect={props.onCollapse}>
            <FoldHorizontalIcon /> <Trans>Collapse all groups</Trans>
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.collapsed} onSelect={props.onExpand}>
            <UnfoldHorizontalIcon /> <Trans>Expand all groups</Trans>
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!props.hidden} onSelect={props.onUnhide}>
            <EyeIcon /> <Trans>Show what is hidden</Trans>
            {props.hidden > 0 && <DropdownMenuShortcut>{props.hidden}</DropdownMenuShortcut>}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">
            <Trans>Export</Trans>
          </DropdownMenuLabel>
          {Object.entries(EXPORTS).map(([kind, label]) => (
            <DropdownMenuItem key={kind} onSelect={() => props.onExport(kind as Export)}>
              {kind === "html" ? <FileTextIcon /> : <ImageDownIcon />} {label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <Line className="hidden @3xl:block" />
      <FindField
        className="hidden min-w-28 @3xl:block"
        fieldRef={props.searchRef}
        text={props.find.text}
        onText={props.find.onText}
        onFocus={props.find.onOpen}
        onStep={props.find.onStep}
        onClose={props.find.onClose}
      />
      <span className="contents @3xl:hidden">
        <IconButton label={t`Search on the canvas`} onClick={props.find.onOpen}>
          <SearchIcon />
        </IconButton>
      </span>
      <Line />
      <ActionButton
        size="sm"
        data-guide="build"
        aria-label={t`Build`}
        className="ml-0.5"
        blocked={props.buildBlocked}
        onClick={props.onBuild}
      >
        <PlayIcon />
        <span className="hidden @md:inline">
          <Trans>Build</Trans>
        </span>
      </ActionButton>
      {/* The shadow of the button takes some of the space. */}
      <span className="w-1 shrink-0" />
    </div>
  );
}
