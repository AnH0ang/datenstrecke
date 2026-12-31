import { t } from "@lingui/core/macro";
import {
  Handle,
  type HandleProps,
  type Node,
  type NodeProps,
  Position,
  useUpdateNodeInternals,
  useViewportStore,
  type ViewportStore,
} from "@xyflow/react";
import { cn } from "cn";
import { ArrowUpRightIcon, CircleAlertIcon, LayersIcon, PlugIcon, PowerOffIcon } from "lucide-react";
import { type CSSProperties, memo, type ReactNode, useEffect } from "react";

import { nodeColor, NodeIcon } from "@/entities/flow";
import { word } from "@/shared/i18n";
import { StatusDot, type Tone } from "@/shared/kit";
import { Tooltip, TooltipContent, TooltipTrigger } from "@datenstrecke/ui/components/tooltip";

import { BODY, handlesOf, hasRows, HEAD, IN, OUT, ROW } from "../model/geometry";
import type { CanvasCard, CanvasPort, Side } from "../model/types";
import { AddPort } from "./AddPort";
import { Folded } from "./Folded";
import { PortMark } from "./PortMark";

export type CardNode = Node<
  {
    card: CanvasCard;
    connectable: boolean;
    vertical: boolean;
    /** The card cannot take the wire that is being dragged. */
    refused: boolean;
    /** The kind of the dataset whose wire is being dragged. Null while none is. */
    carried: string | null;
    /** Of a dataset: a transform can read it. */
    readable: boolean;
    /** Of a dataset: nothing reads it yet. */
    last: boolean;
    onAdd: (id: string) => void;
    onUnfold: (id: string, side: Side) => void;
  },
  "card"
>;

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

/** What is placed inside a card is measured from the inner side of its border. */
const inside = (distance: number) => `calc(${distance}px - var(--line))`;

type MarkProps = HandleProps & {
  kind: string | null | undefined;
  open?: boolean;
  faded?: boolean;
  color?: string | undefined;
  style?: CSSProperties;
};

/** A handle in the shape of what goes through it. */
const MarkedHandle = ({ kind, open = false, faded = false, color, ...props }: MarkProps) => (
  <Handle
    {...props}
    className={cn(
      "size-3! border-0! bg-transparent!",
      // The wire that is being dragged would connect here.
      "[&.connectingto.valid>span]:scale-150 [&.connectingto.valid>span]:bg-main!",
      faded && "opacity-20",
    )}
  >
    <PortMark kind={kind} open={open} color={color} />
  </Handle>
);

const State = ({ card, className }: { card: CanvasCard; className?: string }) => (
  <Tooltip>
    <TooltipTrigger asChild>
      <span
        className={cn(
          "min-w-0 truncate",
          card.error ? "text-destructive-ink" : card.tone === "warning" ? "text-warning-ink" : "text-muted-foreground",
          className,
        )}
      >
        {card.error ?? card.state}
      </span>
    </TooltipTrigger>
    <TooltipContent side="bottom" className="max-w-80">
      {card.error ?? card.reason}
    </TooltipContent>
  </Tooltip>
);

const Mark = ({ card }: { card: CanvasCard }) =>
  card.look === "stub" ? (
    <ArrowUpRightIcon className="size-3.5 shrink-0" />
  ) : card.error ? (
    <CircleAlertIcon className="size-4 shrink-0 text-destructive-ink" />
  ) : card.disabled ? (
    <PowerOffIcon className="size-3.5 shrink-0" />
  ) : (
    <StatusDot tone={card.tone} />
  );

const Folds = ({ data }: { data: CardNode["data"] }) =>
  (["before", "after"] as const).map((side) => (
    <Folded
      key={side}
      id={data.card.id}
      side={side}
      count={data.card.folded?.[side] ?? 0}
      vertical={data.vertical}
      onUnfold={data.onUnfold}
    />
  ));

/**
 * A dataset: a square card with the colour of its kind. It holds a result, so it is the one with a shadow.
 * A node of another flow and a collapsed group are drawn the same way, whatever they stand for.
 */
function DataCard({ data, selected }: NodeProps<CardNode>) {
  const { card, connectable, vertical, refused, carried } = data;
  const detail = useViewportStore(level);
  return (
    <div
      aria-label={`${card.title}, ${card.type}, ${card.state}`}
      data-role={card.role}
      data-status={card.tone}
      className={cn(
        "group/card relative flex h-full w-full flex-col rounded-lg border bg-card text-left shadow-sm transition-opacity",
        (card.look === "stub" || card.hollow) && "border-dashed shadow-none",
        card.error && "shadow-[4px_4px_0_0_var(--destructive)]",
        selected && "shadow-[0_0_0_3px_var(--main),0_0_0_5px_var(--border)]",
        card.disabled && "hatched",
        card.touched && "outline-2 outline-offset-4 outline-main outline-dashed",
        (card.dimmed || refused) && "opacity-30",
        detail === "block" && BLOCKS[card.tone],
        // Zoomed out, an outline would be too thin to see.
        detail === "block" && card.touched && "bg-main",
      )}
    >
      <Folds data={data} />
      {(card.written || card.look !== undefined) && (
        <MarkedHandle
          id={IN}
          type="target"
          position={vertical ? Position.Top : Position.Left}
          isConnectable={false}
          kind={card.type}
        />
      )}
      {detail === "block" ? null : (
        <>
          <div
            className={cn(
              "on-bright flex items-center gap-2 px-2.5 text-foreground",
              detail === "name"
                ? "h-full rounded-[calc(var(--radius)-var(--line))]"
                : "h-7 shrink-0 rounded-t-[calc(var(--radius)-var(--line))] border-b",
              (card.look === "stub" || card.hollow) && "border-dashed",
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
            <Mark card={card} />
          </div>
          {detail === "full" && (
            <div className="flex min-h-0 flex-1 flex-col justify-center gap-0.5 px-2.5">
              <div className="flex items-center gap-1 truncate text-xs text-muted-foreground">
                {card.place && <PlugIcon className="size-3 shrink-0" aria-label={t`Lives outside of the project`} />}
                <span className="truncate">{card.detail}</span>
              </div>
              {card.look !== "stub" && (
                <div className="flex items-center gap-2 text-xs">
                  <State card={card} />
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
      {connectable && data.readable ? (
        <AddPort
          name={card.id}
          kind={card.type}
          vertical={vertical}
          last={data.last}
          selected={selected}
          busy={carried !== null}
          onAdd={data.onAdd}
        />
      ) : (
        <MarkedHandle
          id={OUT}
          type="source"
          position={vertical ? Position.Bottom : Position.Right}
          isConnectable={false}
          kind={card.type}
        />
      )}
    </div>
  );
}

/** The handle of one port. A port that needs a dataset and has none is hollow, so that it asks for one. */
function PortHandle({
  port,
  side,
  at,
  vertical,
  connectable,
  faded,
}: {
  port: CanvasPort;
  side: "in" | "out";
  at: number;
  vertical: boolean;
  connectable: boolean;
  faded: boolean;
}) {
  const position =
    side === "in" ? (vertical ? Position.Top : Position.Left) : vertical ? Position.Bottom : Position.Right;
  const open = !port.wired && port.required;
  return (
    <MarkedHandle
      id={port.port}
      type={side === "in" ? "target" : "source"}
      position={position}
      isConnectable={connectable && side === "in"}
      isConnectableStart={false}
      title={`${port.port}${port.kind ? `: ${word(port.kind)}` : ""}${open ? `, ${t`not wired`}` : ""}`}
      kind={port.kind}
      open={open}
      faded={faded}
      color={port.wired ? nodeColor(port.kind ?? "table") : undefined}
      style={{ [vertical ? "left" : "top"]: inside(at) }}
    />
  );
}

/** A transform: a round, flat block. It does something to datasets, and its ports say to which. */
function TransformCard({ id, data, selected }: NodeProps<CardNode>) {
  const { card, connectable, vertical, refused, carried } = data;
  const detail = useViewportStore(level);
  const rows = hasRows(card);
  const handles = handlesOf(card, vertical);
  // The canvas looks for ports again only when a card changes its size. One more port often fits into the same.
  const measure = useUpdateNodeInternals();
  const places = JSON.stringify(handles);
  useEffect(() => measure(id), [measure, id, places]);
  const [inputs, outputs] = [card.inputs ?? [], card.outputs ?? []];
  const takes = (port: CanvasPort) => carried === null || port.kind === null || port.kind === carried;
  // A transform that is up to date says what it is. One that is not says what is the matter.
  const quiet = !card.disabled && (card.tone === "neutral" || card.tone === "success");
  const label = (port: CanvasPort, side: "in" | "out"): ReactNode => (
    <span
      key={`${side}:${port.port}`}
      className={cn(
        "truncate font-mono text-[11px] leading-5",
        side === "out" && "text-right",
        !port.wired && port.required ? "text-destructive-ink" : "text-muted-foreground",
        side === "in" && !takes(port) && "opacity-30",
      )}
    >
      {port.port}
    </span>
  );
  return (
    <div
      aria-label={`${card.title}, ${card.type}, ${card.state}`}
      data-role={card.role}
      data-status={card.tone}
      className={cn(
        "relative flex h-full w-full flex-col rounded-[20px] border bg-secondary-background text-left transition-opacity",
        // The wire that is being dragged would connect here.
        "has-[.connectingto.valid]:shadow-[0_0_0_3px_var(--main),0_0_0_5px_var(--border)]",
        card.look === "stub" && "border-dashed",
        card.tone === "info" && "border-info-ink",
        card.error && "shadow-[4px_4px_0_0_var(--destructive)]",
        selected && "shadow-[0_0_0_3px_var(--main),0_0_0_5px_var(--border)]",
        card.disabled && "hatched border-dashed",
        card.touched && "outline-2 outline-offset-4 outline-main outline-dashed",
        (card.dimmed || refused) && "opacity-30",
        detail === "block" && BLOCKS[card.tone],
        // Zoomed out, an outline would be too thin to see.
        detail === "block" && card.touched && "bg-main",
      )}
    >
      <Folds data={data} />
      {/* A wire that is let go anywhere on the transform reaches it. Only a drag turns this on, so that the
          card can be moved and selected the rest of the time. */}
      <Handle
        id={BODY}
        type="target"
        position={vertical ? Position.Top : Position.Left}
        isConnectable={connectable}
        isConnectableStart={false}
        className={cn(
          "inset-0! h-full! w-full! transform-none! rounded-[20px]! border-0! bg-transparent! opacity-0",
          carried === null ? "pointer-events-none!" : "pointer-events-auto!",
        )}
      />
      {inputs.map((port, index) => (
        <PortHandle
          key={port.port}
          port={port}
          side="in"
          at={handles.inputs[index]?.at ?? 0}
          vertical={vertical}
          connectable={connectable}
          faded={!takes(port)}
        />
      ))}
      {detail === "block" ? null : detail === "name" ? (
        <div className="flex h-full items-center justify-center gap-2 px-3">
          <NodeIcon type={card.type} className="size-6 shrink-0" />
          <span className="min-w-0 truncate font-mono text-lg font-bold">{card.title}</span>
        </div>
      ) : (
        <>
          <div className="flex shrink-0 items-center gap-1.5 px-2.5" style={{ height: rows ? inside(HEAD) : "100%" }}>
            <span
              className="on-bright flex size-5 shrink-0 items-center justify-center rounded-full border"
              style={{ background: card.tint ?? "var(--muted)" }}
            >
              <NodeIcon type={card.type} className="size-3 text-foreground" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-mono text-[12px] leading-4 font-bold">{card.title}</span>
              <State
                card={{ ...card, state: quiet ? card.detail : card.state }}
                className="block text-[11px] leading-3.5"
              />
            </span>
            <Mark card={card} />
          </div>
          {rows && (
            <div className="grid grid-cols-2 gap-x-2 px-3" style={{ gridAutoRows: ROW }}>
              {Array.from({ length: Math.max(inputs.length, outputs.length) }, (_, index) => [
                inputs[index] ? label(inputs[index], "in") : <span key={`in:${index}`} />,
                outputs[index] ? label(outputs[index], "out") : <span key={`out:${index}`} />,
              ])}
            </div>
          )}
        </>
      )}
      {outputs.map((port, index) => (
        <PortHandle
          key={port.port}
          port={port}
          side="out"
          at={handles.outputs[index]?.at ?? 0}
          vertical={vertical}
          connectable={false}
          faded={false}
        />
      ))}
    </div>
  );
}

export const Card = memo(function Card(props: NodeProps<CardNode>) {
  const { card } = props.data;
  return card.role === "transform" && card.look === undefined ? <TransformCard {...props} /> : <DataCard {...props} />;
});
