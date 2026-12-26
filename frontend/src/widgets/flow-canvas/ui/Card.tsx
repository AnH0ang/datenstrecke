import { Handle, type Node, type NodeProps, Position, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { ArrowUpRightIcon, CircleAlertIcon, LayersIcon } from "lucide-react";
import { memo } from "react";

import { nodeColor, NodeIcon } from "@/entities/flow";
import { StatusDot, type Tone } from "@/shared/kit";
import { outputShare } from "@/shared/lib/layout";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/shared/ui/tooltip";

import type { CanvasCard } from "../model/types";

export type CardNode = Node<{ card: CanvasCard; connectable: boolean; vertical: boolean; refused: boolean }, "card">;

/** A card renders again only when a threshold of the zoom is crossed. */
const level = (state: ViewportStore) => {
  const zoom = state.transform[2];
  return zoom >= 0.6 ? "full" : zoom >= 0.3 ? "name" : "block";
};

const BLOCKS: Record<Tone, string> = {
  success: "bg-success",
  warning: "bg-warning",
  info: "bg-info",
  destructive: "bg-destructive",
  neutral: "bg-card",
};

const HANDLE = "!size-3 !rounded-full !border-2 !border-border !bg-secondary-background hover:!bg-main";

export const Card = memo(function Card({ data, selected }: NodeProps<CardNode>) {
  const { card, connectable, vertical, refused } = data;
  const detail = useViewportStore(level);
  const several = card.outputs.length > 1;
  return (
    <div
      aria-label={`${card.title}, ${card.type}, ${card.state}`}
      data-status={card.tone}
      className={cn(
        "relative flex h-full w-full flex-col rounded-lg border bg-card text-left shadow-sm transition-opacity",
        card.look === "stub" && "border-dashed shadow-none",
        card.error && "shadow-[4px_4px_0_0_var(--destructive)]",
        selected && "shadow-[0_0_0_3px_var(--main),0_0_0_5px_var(--border)]",
        (card.dimmed || refused) && "opacity-30",
        detail === "block" && BLOCKS[card.tone],
      )}
    >
      {card.type !== "source" && (
        <Handle
          type="target"
          position={vertical ? Position.Top : Position.Left}
          isConnectable={connectable}
          className={HANDLE}
        />
      )}
      {detail === "block" ? null : (
        <>
          <div
            className={cn(
              "on-bright flex items-center gap-2 px-2.5 text-foreground",
              detail === "name" ? "h-full rounded-[3px]" : "h-7 shrink-0 rounded-t-[3px] border-b",
              card.look === "stub" && "border-dashed",
            )}
            style={{ background: card.tint ?? nodeColor(card.type) }}
          >
            {card.look === "box" ? (
              <LayersIcon className="size-4 shrink-0" />
            ) : (
              <NodeIcon type={card.type} className="size-4 shrink-0" />
            )}
            <span
              className={cn(
                "min-w-0 flex-1 truncate font-mono font-bold",
                detail === "name" ? "text-lg" : "text-[13px]",
              )}
            >
              {card.title}
            </span>
            {card.look === "stub" ? (
              <ArrowUpRightIcon className="size-3.5 shrink-0" />
            ) : card.error ? (
              <CircleAlertIcon className="size-4 shrink-0 text-destructive-ink" />
            ) : (
              <StatusDot tone={card.tone} />
            )}
          </div>
          {detail === "full" && (
            <div className="flex min-h-0 flex-1 flex-col justify-center gap-0.5 px-2.5">
              <div className="truncate text-xs text-muted-foreground">{card.detail}</div>
              {card.look !== "stub" && (
                <div className="flex items-center gap-2 text-xs">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span
                        className={cn(
                          "min-w-0 truncate",
                          card.error
                            ? "text-destructive-ink"
                            : card.tone === "warning"
                              ? "text-warning-ink"
                              : "text-muted-foreground",
                        )}
                      >
                        {card.error ?? card.state}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent side="bottom" className="max-w-80">
                      {card.error ?? card.reason}
                    </TooltipContent>
                  </Tooltip>
                  {card.checks && (
                    <span className="ml-auto flex shrink-0 items-center gap-1 text-muted-foreground">
                      <StatusDot tone={card.checks.tone} className="size-2" /> {card.checks.label}
                    </span>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
      {card.type !== "sink" &&
        card.outputs.map((output, index) => (
          <Handle
            key={output}
            id={output || null}
            type="source"
            position={vertical ? Position.Bottom : Position.Right}
            isConnectable={connectable}
            className={HANDLE}
            style={
              several ? { [vertical ? "left" : "top"]: `${outputShare(index, card.outputs.length) * 100}%` } : undefined
            }
            title={output}
          />
        ))}
    </div>
  );
});
