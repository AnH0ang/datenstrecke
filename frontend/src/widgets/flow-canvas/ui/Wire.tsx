import { BaseEdge, type Edge, EdgeLabelRenderer, type EdgeProps, getSmoothStepPath } from "@xyflow/react";
import { PlusIcon } from "lucide-react";
import { memo } from "react";

import { Button } from "@/shared/ui/button";

import type { Point } from "@/shared/lib/layout";

import { wirePath, wireWay } from "../model/route";
import type { CanvasEdge } from "../model/types";

export type WireEdge = Edge<
  {
    edge: CanvasEdge;
    onInsert?: ((edge: CanvasEdge, at: { x: number; y: number }) => void) | undefined;
    dimmed: boolean;
    /** The way that the layout found around the cards. Not for a wire whose card was moved by hand. */
    route?: Point[] | undefined;
    vertical: boolean;
  },
  "wire"
>;

/**
 * A wire goes the way that the layout found around the cards. Without one, as when a card was dragged, it runs as
 * a smooth step. A wire into a transform has a plus that puts another transform before it.
 */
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
  const way = wireWay({ x: sourceX, y: sourceY }, { x: targetX, y: targetY }, data?.route, data?.vertical ?? false);
  const [path, x, y] = way
    ? wirePath(way)
    : getSmoothStepPath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, borderRadius: 10 });
  const active = data?.edge.active;
  return (
    <g className="group/wire">
      <BaseEdge
        path={path}
        interactionWidth={18}
        style={{
          strokeWidth: selected || active ? 3 : 2,
          stroke: active ? "var(--info)" : "var(--wire)",
          // A model is not rows. Its wire is dashed, so that the eye follows it apart from the data.
          strokeDasharray: data?.edge.kind === "model" ? "6 4" : undefined,
          opacity: data?.dimmed ? 0.25 : 1,
        }}
      />
      <EdgeLabelRenderer>
        <div
          className="nodrag nopan pointer-events-auto absolute flex items-center gap-1"
          style={{ transform: `translate(-50%, -50%) translate(${x}px, ${y}px)` }}
        >
          {data?.onInsert && (
            <Button
              variant="outline"
              size="icon-xs"
              className="size-5 rounded-full opacity-0 shadow-none transition-opacity hover:translate-x-0 hover:translate-y-0 hover:bg-main hover:opacity-100 focus-visible:opacity-100"
              aria-label={`Insert a transform between ${data.edge.source} and ${data.edge.target}`}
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
