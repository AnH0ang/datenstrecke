import { t } from "@lingui/core/macro";
import { type Node, type NodeProps, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { ChevronDownIcon, MoreHorizontalIcon } from "lucide-react";
import { memo } from "react";

import type { Point } from "@/shared/lib/layout";
import { Button } from "@/shared/ui/button";

export type FrameNode = Node<
  {
    label: string;
    onToggle: (label: string) => void;
    onOpen?: ((label: string) => void) | undefined;
    /** Called with the place on the screen where the actions of the group are to appear. */
    onMenu?: ((label: string, at: Point) => void) | undefined;
  },
  "frame"
>;

/** Below half its size, a title cannot be read. It then keeps its size on the screen, in steps. */
const scaleOf = (state: ViewportStore) => (state.transform[2] >= 0.5 ? 1 : Math.round(4 / state.transform[2]) / 4);

/** A group is a visual frame, one level deep. */
export const Frame = memo(function Frame({ data }: NodeProps<FrameNode>) {
  const scale = useViewportStore(scaleOf);
  return (
    <div className="h-full w-full rounded-xl border border-dashed bg-secondary/60">
      <div
        className={cn(
          // React Flow lets the pointer through a node that nobody can select or drag. Only the title takes it.
          "nopan pointer-events-auto flex w-fit items-center gap-1 px-2 py-1.5",
          // A title that is larger than its place in the frame stands on top of it.
          scale > 1 && "absolute bottom-full left-0 origin-bottom-left px-0 py-0 whitespace-nowrap",
        )}
        style={{ transform: scale > 1 ? `scale(${scale})` : undefined }}
      >
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label={t`Collapse ${data.label}`}
          onClick={() => data.onToggle(data.label)}
        >
          <ChevronDownIcon />
        </Button>
        {data.onOpen ? (
          <button
            type="button"
            className="font-mono text-xs font-bold text-foreground hover:underline"
            onClick={() => data.onOpen?.(data.label)}
          >
            {data.label}
          </button>
        ) : (
          <span className="font-mono text-xs font-bold text-foreground">{data.label}</span>
        )}
        {data.onMenu && (
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label={t`Actions for ${data.label}`}
            onClick={(event) => {
              const { left, bottom } = event.currentTarget.getBoundingClientRect();
              data.onMenu?.(data.label, { x: left, y: bottom });
            }}
          >
            <MoreHorizontalIcon />
          </Button>
        )}
      </div>
    </div>
  );
});
