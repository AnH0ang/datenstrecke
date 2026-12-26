import { Handle, type Node, type NodeProps, Position, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { ArrowUpRightIcon, CircleAlertIcon, LayersIcon } from "lucide-react";
import { memo } from "react";

import { NodeIcon } from "@/entities/flow";
import { StatusDot, type Tone } from "@/shared/kit";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/shared/ui/tooltip";

import type { CanvasCard } from "../model/types";

export type CardNode = Node<{ card: CanvasCard; connectable: boolean; vertical: boolean; refused: boolean }, "card">;

/** A card renders again only when a threshold of the zoom is crossed. */
const level = (state: ViewportStore) => {
  const zoom = state.transform[2];
  return zoom >= 0.6 ? "full" : zoom >= 0.3 ? "name" : "block";
};

const BLOCKS: Record<Tone, string> = {
  success: "bg-success/25",
  warning: "bg-warning/25",
  info: "bg-info/25",
  destructive: "bg-destructive/30",
  neutral: "bg-muted",
};

const HANDLE = "!size-2.5 !rounded-full !border-2 !border-background !bg-muted-foreground/70 hover:!bg-foreground";

export const Card = memo(function Card({ data, selected }: NodeProps<CardNode>) {
  const { card, connectable, vertical, refused } = data;
  const detail = useViewportStore(level);
  const several = card.outputs.length > 1;
  return (
    <div
      aria-label={`${card.title}, ${card.type}, ${card.state}`}
      data-status={card.tone}
      className={cn(
        "relative flex h-full w-full flex-col justify-center gap-1 rounded-lg border bg-card px-3 text-left shadow-xs transition-opacity",
        card.look === "stub" && "border-dashed bg-background shadow-none",
        selected && "outline-2 outline-offset-1 outline-ring",
        card.error && "border-destructive",
        (card.dimmed || refused) && "opacity-30",
        detail === "block" && BLOCKS[card.tone],
      )}
      style={card.tint ? { borderLeft: `4px solid ${card.tint}` } : undefined}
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
          <div className="flex items-center gap-2">
            {card.look === "box" ? (
              <LayersIcon className="size-4 shrink-0 text-muted-foreground" />
            ) : (
              <NodeIcon type={card.type} className="size-4 shrink-0 text-muted-foreground" />
            )}
            <span
              className={cn(
                "min-w-0 flex-1 truncate font-mono font-medium",
                detail === "name" ? "text-lg" : "text-[13px]",
              )}
            >
              {card.title}
            </span>
            {card.look === "stub" ? (
              <ArrowUpRightIcon className="size-3.5 shrink-0 text-muted-foreground" />
            ) : card.error ? (
              <CircleAlertIcon className="size-4 shrink-0 text-destructive" />
            ) : (
              <StatusDot tone={card.tone} />
            )}
          </div>
          {detail === "full" && (
            <>
              <div className="truncate text-xs text-muted-foreground">{card.detail}</div>
              {card.look !== "stub" && (
                <div className="flex items-center gap-2 text-xs">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span
                        className={cn(
                          "min-w-0 truncate",
                          card.error
                            ? "text-destructive"
                            : card.tone === "warning"
                              ? "text-warning"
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
                      <StatusDot tone={card.checks.tone} className="size-1.5" /> {card.checks.label}
                    </span>
                  )}
                </div>
              )}
            </>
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
              several
                ? { [vertical ? "left" : "top"]: `${((index + 1) / (card.outputs.length + 1)) * 100}%` }
                : undefined
            }
            title={output}
          />
        ))}
    </div>
  );
});
