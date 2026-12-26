import type { ReactNode } from "react";

import { NODE_TYPES, NodeTile, type NodeType, nodeTypeLabel } from "@/entities/flow";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";

type Point = { x: number; y: number };

const Items = ({ types, onPick }: { types: NodeType[]; onPick: (type: NodeType) => void }) =>
  types.map((type) => (
    <DropdownMenuItem key={type} onSelect={() => onPick(type)}>
      <NodeTile type={type} />
      <span>
        <span className="block font-mono text-[13px] font-bold">{type}</span>
        <span className="block text-xs text-muted-foreground">{nodeTypeLabel(type)}</span>
      </span>
    </DropdownMenuItem>
  ));

/** The nine node types, from a button. */
export const AddMenu = ({ children, onPick }: { children: ReactNode; onPick: (type: NodeType) => void }) => (
  <DropdownMenu>
    <DropdownMenuTrigger asChild>{children}</DropdownMenuTrigger>
    <DropdownMenuContent className="w-60" align="center" side="top">
      <Items types={NODE_TYPES} onPick={onPick} />
    </DropdownMenuContent>
  </DropdownMenu>
);

/** The same menu where the pointer let go of a connection. */
export const AddMenuAt = ({
  at,
  types,
  title,
  onPick,
  onClose,
}: {
  at: Point | null;
  types: NodeType[];
  title: string;
  onPick: (type: NodeType) => void;
  onClose: () => void;
}) => (
  <DropdownMenu open={at !== null} onOpenChange={(open) => !open && onClose()}>
    <DropdownMenuTrigger asChild>
      <span className="fixed size-px" style={{ left: at?.x ?? 0, top: at?.y ?? 0 }} aria-hidden />
    </DropdownMenuTrigger>
    <DropdownMenuContent className="w-60" align="start">
      <DropdownMenuLabel className="text-xs text-muted-foreground">{title}</DropdownMenuLabel>
      <Items types={types} onPick={onPick} />
    </DropdownMenuContent>
  </DropdownMenu>
);
