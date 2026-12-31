import { plural } from "@lingui/core/macro";
import { cn } from "cn";
import { ChevronDownIcon, ChevronLeftIcon, ChevronRightIcon, ChevronUpIcon } from "lucide-react";

import type { Side } from "../model/types";

type Props = { id: string; count: number; side: Side; vertical: boolean; onUnfold: (id: string, side: Side) => void };

/** Says at the corner of a card how much is hidden behind it, and brings it back. */
export function Folded({ id, count, side, vertical, onUnfold }: Props) {
  if (!count) return null;
  const before = side === "before";
  const Icon = vertical ? (before ? ChevronUpIcon : ChevronDownIcon) : before ? ChevronLeftIcon : ChevronRightIcon;
  const text = before
    ? plural(count, { one: `Show the # node before ${id}`, other: `Show the # nodes before ${id}` })
    : plural(count, { one: `Show the # node after ${id}`, other: `Show the # nodes after ${id}` });
  return (
    <button
      type="button"
      aria-label={text}
      // Not a tooltip of our own: in Safari it opens under the pointer and takes the click.
      title={text}
      className={cn(
        "nodrag nopan on-bright absolute z-10 flex h-5 items-center border bg-secondary-background px-1 text-[11px] leading-none font-bold hover:bg-main",
        before ? "flex-row" : "flex-row-reverse",
        vertical
          ? before
            ? "top-0 right-3 -translate-y-1/2"
            : "right-3 bottom-0 translate-y-1/2"
          : before
            ? "bottom-0 left-3 translate-y-1/2"
            : "right-3 bottom-0 translate-y-1/2",
      )}
      onClick={(event) => {
        event.stopPropagation();
        onUnfold(id, side);
      }}
    >
      <Icon className="size-3.5" strokeWidth={3} /> {count}
    </button>
  );
}
