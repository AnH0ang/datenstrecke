import { Button } from "@datenstrecke/ui/components/button";
import type { Node, NodeProps } from "@xyflow/react";
import { ChevronDownIcon } from "lucide-react";
import { memo } from "react";

export type FrameNode = Node<
  { label: string; onToggle: (label: string) => void; onOpen?: ((label: string) => void) | undefined },
  "frame"
>;

/** A group is a visual frame, one level deep. */
export const Frame = memo(function Frame({ data }: NodeProps<FrameNode>) {
  return (
    <div className="h-full w-full rounded-xl border border-dashed bg-secondary/60">
      <div className="nopan flex items-center gap-1 px-2 py-1.5">
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label={`Collapse ${data.label}`}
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
      </div>
    </div>
  );
});
