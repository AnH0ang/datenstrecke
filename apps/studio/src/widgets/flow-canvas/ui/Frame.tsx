import { t } from "@lingui/core/macro";
import { type Node, type NodeProps, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { ChevronDownIcon, MoreHorizontalIcon } from "lucide-react";
import { memo } from "react";

import type { Point } from "@/shared/lib/layout";
import { Button } from "@datenstrecke/ui/components/button";

export type FrameNode = Node<
  {
    group: string;
    /** Its name in the frame around it. */
    label: string;
    /** Whether there is a frame around it. */
    inner: boolean;
    onToggle: (group: string) => void;
    onOpen?: ((group: string) => void) | undefined;
    /** Called with the place on the screen where the actions of the group are to appear. */
    onMenu?: ((group: string, at: Point) => void) | undefined;
  },
  "frame"
>;

/** Below half its size, a title cannot be read. It then keeps its size on the screen, in steps. */
const scaleOf = (state: ViewportStore) => (state.transform[2] >= 0.5 ? 1 : Math.round(4 / state.transform[2]) / 4);

/** How large a title can be and still be above the first card of its frame. */
const ROOM = 2.5;

/** The frame of a group. It can stand in the frame of another one. */
export const Frame = memo(function Frame({ data }: NodeProps<FrameNode>) {
  const scale = useViewportStore(scaleOf);
  if (scale > 1 && data.inner) {
    // On top of its frame, it would cover the title of the frame around it.
    const size = Math.min(scale, ROOM);
    return (
      <div className="h-full w-full rounded-xl border border-dashed bg-secondary/60">
        <button
          type="button"
          aria-label={t`Collapse ${data.label}`}
          className="nopan pointer-events-auto flex origin-top-left items-center px-1 font-mono text-xs font-bold text-foreground"
          style={{ transform: `scale(${size})`, maxWidth: `${100 / size}%` }}
          onClick={() => data.onToggle(data.group)}
        >
          <ChevronDownIcon className="size-3 shrink-0" />
          <span className="truncate">{data.label}</span>
        </button>
      </div>
    );
  }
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
          onClick={() => data.onToggle(data.group)}
        >
          <ChevronDownIcon />
        </Button>
        {data.onOpen ? (
          <button
            type="button"
            className="font-mono text-xs font-bold text-foreground hover:underline"
            onClick={() => data.onOpen?.(data.group)}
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
              data.onMenu?.(data.group, { x: left, y: bottom });
            }}
          >
            <MoreHorizontalIcon />
          </Button>
        )}
      </div>
    </div>
  );
});
