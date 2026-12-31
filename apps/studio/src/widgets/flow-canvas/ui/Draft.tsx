import { t } from "@lingui/core/macro";
import { Handle, type Node, type NodeProps, Position } from "@xyflow/react";
import { cn } from "cn";
import { PlusIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Popover, PopoverAnchor, PopoverContent } from "@datenstrecke/ui/components/popover";

import { IN } from "../model/geometry";

export type DraftNode = Node<
  {
    vertical: boolean;
    /** It goes onto a wire, where there is no room for a card before the layout has made some. */
    small: boolean;
    picker: ReactNode;
    onClose: () => void;
  },
  "draft"
>;

/** The place of a card that is about to be added, with the choice of what it becomes. */
export function Draft({ data }: NodeProps<DraftNode>) {
  return (
    <Popover open onOpenChange={(open) => !open && data.onClose()}>
      <PopoverAnchor asChild>
        <div
          data-draft
          className={cn(
            "on-main relative flex h-full w-full items-center justify-center gap-1.5 border text-xs font-bold",
            data.small ? "rounded-full" : "rounded-[20px] border-dashed",
          )}
        >
          {!data.small && (
            <Handle
              id={IN}
              type="target"
              position={data.vertical ? Position.Top : Position.Left}
              isConnectable={false}
              className="size-3! rounded-full! border-2! border-border! bg-secondary-background!"
            />
          )}
          <PlusIcon className="size-4" strokeWidth={3} aria-hidden />
          {!data.small && t`New transform`}
        </div>
      </PopoverAnchor>
      {/* The card moves on the screen with the canvas, which no scroll or resize event tells. */}
      <PopoverContent
        align={data.small ? "center" : "start"}
        sideOffset={8}
        collisionPadding={12}
        updatePositionStrategy="always"
        className="w-96 p-0"
        aria-label={t`Add a transform`}
      >
        {data.picker}
      </PopoverContent>
    </Popover>
  );
}
