import { Trans } from "@lingui/react/macro";
import { type ConnectionLineComponentProps, getSmoothStepPath, useReactFlow } from "@xyflow/react";

import { type Box, boxAt, draftBox, landing } from "../model/draft";
import { wirePath } from "../model/route";
import type { CardNode } from "./Card";
import type { AnyNode } from "./nodes";

/**
 * A wire while it is pulled out of a dataset. Over the empty canvas it ends in the outline of the transform that is
 * added when it is let go, right where that will be.
 */
export function Pull(props: ConnectionLineComponentProps<AnyNode>) {
  const { fromX, fromY, toX, toY, fromPosition, toPosition, fromNode, toHandle, connectionStatus } = props;
  const flow = useReactFlow<AnyNode>();
  if (fromNode.type !== "card") return null;
  const { card, vertical } = fromNode.data as CardNode["data"];
  const from = { x: fromX, y: fromY };
  const pointer = { x: toX, y: toY };
  const cards = flow.getNodes().flatMap((node): Box[] => {
    const { width = 0, height = 0, position } = node;
    return node.type === "card" ? [{ ...position, width, height }] : [];
  });
  const free = connectionStatus !== "valid" && toHandle?.type !== "target" && !boxAt(pointer, cards);
  const to = free ? landing(pointer, from, vertical) : pointer;
  const [path] =
    wirePath(from, to, undefined, vertical) ??
    getSmoothStepPath({
      sourceX: from.x,
      sourceY: from.y,
      targetX: to.x,
      targetY: to.y,
      sourcePosition: fromPosition,
      targetPosition: toPosition,
      borderRadius: 10,
    });
  const box = draftBox(to, vertical);
  return (
    <>
      <path
        d={path}
        fill="none"
        stroke={connectionStatus === "valid" ? "var(--main)" : "var(--wire)"}
        strokeWidth={3}
        strokeDasharray={card.type === "model" ? "6 4" : undefined}
      />
      {free && (
        <g data-draft>
          <rect {...box} rx={20} fill="var(--card)" stroke="var(--border)" strokeWidth={2} strokeDasharray="6 4" />
          <text
            x={box.x + box.width / 2}
            y={box.y + box.height / 2}
            textAnchor="middle"
            dominantBaseline="central"
            fill="var(--foreground)"
            className="text-xs font-bold"
          >
            <Trans>+ New transform</Trans>
          </text>
        </g>
      )}
    </>
  );
}
