import { BaseEdge, type Edge, EdgeLabelRenderer, type EdgeProps, getSmoothStepPath } from "@xyflow/react";
import { PlusIcon } from "lucide-react";
import { memo } from "react";

import { Button } from "@/shared/ui/button";

import type { CanvasEdge } from "../model/types";

export type WireEdge = Edge<
  {
    edge: CanvasEdge;
    onInsert?: ((edge: CanvasEdge, at: { x: number; y: number }) => void) | undefined;
    dimmed: boolean;
  },
  "wire"
>;

/** Edges are not routed. They run as smooth steps, with a plus that puts a node between the two. */
export const Wire = memo(function Wire({
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  selected,
}: EdgeProps<WireEdge>) {
  const [path, x, y] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 10,
  });
  const active = data?.edge.active;
  return (
    <g className="group/wire">
      <BaseEdge
        path={path}
        interactionWidth={18}
        style={{
          strokeWidth: selected ? 2 : 1.5,
          stroke: active
            ? "var(--info)"
            : selected
              ? "var(--foreground)"
              : "color-mix(in oklab, var(--muted-foreground) 45%, transparent)",
          opacity: data?.dimmed ? 0.25 : 1,
        }}
      />
      <EdgeLabelRenderer>
        <div
          className="nodrag nopan pointer-events-auto absolute flex items-center gap-1"
          style={{ transform: `translate(-50%, -50%) translate(${x}px, ${y}px)` }}
        >
          {data?.edge.label && (
            <span className="rounded-sm border bg-background px-1 font-mono text-[10px] text-muted-foreground">
              {data.edge.label}
            </span>
          )}
          {data?.onInsert && (
            <Button
              variant="outline"
              size="icon-xs"
              className="size-5 rounded-full opacity-0 transition-opacity hover:opacity-100 focus-visible:opacity-100"
              aria-label={`Insert a node between ${data.edge.source} and ${data.edge.target}`}
              onClick={(event) => data.onInsert?.(data.edge, { x: event.clientX, y: event.clientY })}
            >
              <PlusIcon />
            </Button>
          )}
        </div>
      </EdgeLabelRenderer>
    </g>
  );
});
