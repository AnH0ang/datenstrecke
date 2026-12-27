import { PlugIcon } from "lucide-react";
import type { ReactNode } from "react";

import { nodeLabel, NodeTile, TRANSFORM_TYPES, type TransformType } from "@/entities/flow";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";

type Point = { x: number; y: number };
/** What can be added to a flow: a dataset that is read from a connection, or a transform. */
export type Addition = TransformType | "dataset";

const Transforms = ({ types, onPick }: { types: TransformType[]; onPick: (choice: Addition) => void }) =>
  types.map((type) => (
    <DropdownMenuItem key={type} onSelect={() => onPick(type)}>
      <NodeTile type={type} />
      <span>
        <span className="block font-mono text-[13px] font-bold">{type}</span>
        <span className="block text-xs text-muted-foreground">{nodeLabel(type)}</span>
      </span>
    </DropdownMenuItem>
  ));

const Dataset = ({ onPick }: { onPick: (choice: Addition) => void }) => (
  <DropdownMenuItem onSelect={() => onPick("dataset")}>
    <span className="on-bright inline-flex size-7 shrink-0 items-center justify-center rounded-sm border bg-pop-lime">
      <PlugIcon className="size-4 text-foreground" />
    </span>
    <span>
      <span className="block font-mono text-[13px] font-bold">dataset</span>
      <span className="block text-xs text-muted-foreground">Read files or a table from a connection</span>
    </span>
  </DropdownMenuItem>
);

const Heading = ({ children }: { children: ReactNode }) => (
  <DropdownMenuLabel className="text-xs text-muted-foreground">{children}</DropdownMenuLabel>
);

/** Everything a flow is made of, in its two groups, from a button. */
export const AddMenu = ({ children, onPick }: { children: ReactNode; onPick: (choice: Addition) => void }) => (
  <DropdownMenu>
    <DropdownMenuTrigger asChild>{children}</DropdownMenuTrigger>
    <DropdownMenuContent className="max-h-[70vh] w-64 overflow-auto" align="center" side="top">
      <Heading>Datasets</Heading>
      <Dataset onPick={onPick} />
      <DropdownMenuSeparator />
      <Heading>Transforms</Heading>
      <Transforms types={TRANSFORM_TYPES} onPick={onPick} />
    </DropdownMenuContent>
  </DropdownMenu>
);

/** The same menu where the pointer let go of a wire. After a dataset it offers the transforms that can read it. */
export const AddMenuAt = ({
  at,
  types,
  title,
  onPick,
  onClose,
}: {
  at: Point | null;
  /** The transforms to offer. Without them the menu offers everything. */
  types?: TransformType[] | undefined;
  title: string;
  onPick: (choice: Addition) => void;
  onClose: () => void;
}) => (
  <DropdownMenu open={at !== null} onOpenChange={(open) => !open && onClose()}>
    <DropdownMenuTrigger asChild>
      <span className="fixed size-px" style={{ left: at?.x ?? 0, top: at?.y ?? 0 }} aria-hidden />
    </DropdownMenuTrigger>
    <DropdownMenuContent className="max-h-[70vh] w-64 overflow-auto" align="start">
      <Heading>{title}</Heading>
      {!types && <Dataset onPick={onPick} />}
      <Transforms types={types ?? TRANSFORM_TYPES} onPick={onPick} />
    </DropdownMenuContent>
  </DropdownMenu>
);
