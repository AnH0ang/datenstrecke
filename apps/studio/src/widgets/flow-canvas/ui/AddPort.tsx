import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Handle, Position, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { PlusIcon } from "lucide-react";
import { type MouseEvent, useRef } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@datenstrecke/ui/components/tooltip";

import { DATA_SIZE, OUT } from "../model/geometry";
import { PortMark } from "./PortMark";

/** How far the pointer may move before a press becomes a drag. */
export const PRESS = 4;

/** What is pointed at keeps its size on the screen when the canvas is zoomed out, up to twice its own. In steps. */
const scaleOf = (state: ViewportStore) => Math.min(2, Math.max(1, Math.round(4 / state.transform[2]) / 4));

const HANDLE = 12;
const PLUS = 24;
/** How far the button and the area around it reach into the card, where a press would otherwise move the card. */
const INTO = { plus: 8, area: 12 };
/** How far the area reaches out of the card. A wire leaves less room, because it has a button of its own. */
const OUT_OF = { free: 44, wired: 20 };
const ALONG = 120;

type Props = {
  name: string;
  /** What the dataset holds: a table is round, a model a diamond, an evaluation a square. */
  kind: string;
  vertical: boolean;
  /** Nothing reads the dataset yet. It is where a flow goes on, so its button is always there. */
  last: boolean;
  selected: boolean;
  /** A wire is on its way somewhere. */
  busy: boolean;
  onAdd: (name: string) => void;
};

/**
 * The port that a dataset is read from. A click adds a transform after it, and a drag pulls a wire. The dot is small,
 * but the whole edge of the card around it takes the pointer, and a button grows out of it as the pointer gets near.
 */
export function AddPort({ name, kind, vertical, last, selected, busy, onAdd }: Props) {
  const scale = useViewportStore(scaleOf);
  const pressed = useRef({ x: 0, y: 0 });
  const plus = PLUS * scale;
  const into = INTO.area * scale;
  const deep = into + (last ? OUT_OF.free * scale : OUT_OF.wired);
  const along = Math.min(ALONG, vertical ? DATA_SIZE.width : DATA_SIZE.height);
  // Measured from the corner of the handle, whose middle is on the edge of the card.
  const box = (outwards: { from: number; size: number }, size: number) => {
    const [main, cross] = [HANDLE / 2 + outwards.from, (HANDLE - size) / 2];
    return vertical
      ? { top: main, left: cross, height: outwards.size, width: size }
      : { left: main, top: cross, width: outwards.size, height: size };
  };
  const click = (event: MouseEvent) => {
    const { x, y } = pressed.current;
    // A click without a pointer, as a screen reader makes it, has no place and is never the end of a drag.
    if (event.detail === 0 || Math.hypot(event.clientX - x, event.clientY - y) <= PRESS) onAdd(name);
  };
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Handle
          id={OUT}
          type="source"
          position={vertical ? Position.Bottom : Position.Right}
          role="button"
          aria-label={t`Add a transform after ${name}`}
          className="group/port size-3! cursor-pointer! border-0! bg-transparent!"
          onMouseDown={(event) => {
            pressed.current = { x: event.clientX, y: event.clientY };
          }}
          onClick={click}
        >
          <PortMark kind={kind} />
          {!busy && (
            <>
              <span className="absolute" style={box({ from: -into, size: deep }, along)} />
              <span
                className={cn(
                  "absolute flex items-center justify-center transition-[opacity,scale] duration-100 motion-reduce:transition-none",
                  !last &&
                    !selected &&
                    "pointer-events-none scale-50 opacity-0 group-hover/card:pointer-events-auto group-hover/card:scale-100 group-hover/card:opacity-100",
                )}
                style={box({ from: -INTO.plus, size: plus }, plus)}
              >
                <span
                  className={cn(
                    "on-bright absolute inset-0 border bg-secondary-background transition-[background-color,scale] duration-100 group-hover/port:scale-115 group-hover/port:bg-main motion-reduce:transition-none",
                    kind === "model"
                      ? "inset-[12%] rotate-45 rounded-sm"
                      : kind === "evaluation"
                        ? "rounded-sm"
                        : "rounded-full",
                  )}
                />
                <PlusIcon className="relative size-3/5 text-(--ink)" strokeWidth={3} aria-hidden />
              </span>
            </>
          )}
        </Handle>
      </TooltipTrigger>
      {!busy && (
        <TooltipContent side={vertical ? "right" : "bottom"} align="start" sideOffset={plus / 2}>
          <Trans>Click to add a transform, drag to connect one</Trans>
        </TooltipContent>
      )}
    </Tooltip>
  );
}
