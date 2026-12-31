import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { type KeyboardEvent, type ReactNode, useRef, useState } from "react";
import { type Compactor, GridLayout, type Layout, type LayoutItem } from "react-grid-layout";

import { COLUMNS, GAP, leastOf, type Place, placesOf, ROW, tidy } from "@/entities/report";
import { useWidth } from "@/shared/lib/hooks/use-width";
import { useMedia } from "@/shared/lib/media";

import { moved, nudge, type RowsOf, type Tile } from "../model/draft";
import { useEdgeScroll } from "../model/use-edge-scroll";
import type { TileEdit } from "./TileTitle";
import { type TileActions, TileTools } from "./TileTools";

/** Below this width, the page shows its tiles below each other. It is the same as `@2xl` in the styles. */
const WIDE = 672;
/** Where a tile can be taken to change its size. Its upper edge has the tools, and nothing stays above it anyway. */
const HANDLES = ["e", "s", "w", "se", "sw"] as const;

const placeOf = ({ x, y, w, h }: LayoutItem): Place => ({ x, y, width: w, height: h });

/** What is being dragged, and where everything was when that began. */
type Moving = { at: number; places: Place[]; resize: boolean };

/** Where the tiles go while one of them moves. The library asks this in the place of its own rules. */
function useArranger() {
  const moving = useRef<Moving | null>(null);
  const compactor = useRef<Compactor>({
    type: "vertical",
    allowOverlap: false,
    compact: (layout) => {
      const now = moving.current;
      const item = now && layout[now.at];
      const next = !item
        ? tidy(layout.map(placeOf))
        : now.resize
          ? tidy(now.places.with(now.at, placeOf(item)), now.at)
          : moved(now.places, now.at, placeOf(item));
      return layout.map((item, index) => ({ ...item, x: next[index]?.x ?? item.x, y: next[index]?.y ?? item.y }));
    },
  });
  return {
    compactor: compactor.current,
    begin: (next: Moving) => {
      moving.current = next.at < 0 ? null : next;
    },
    finish: () => {
      moving.current = null;
    },
  };
}

type Props = {
  tiles: Tile[];
  rowsOf: RowsOf;
  selected: string | null;
  onSelect: (id: string | null) => void;
  nameOf: (tile: Tile) => string;
  onArrange: (places: Place[], about?: string) => void;
  onChange: (id: string, ...change: Parameters<TileEdit["onChange"]>) => void;
  actionsOf: (tile: Tile, places: Place[]) => TileActions;
  children: (tile: Tile, edit: TileEdit) => ReactNode;
};

/** The page while it is edited: every tile can be dragged, and taken at its edges to change its size. */
export function ReportCanvas(props: Props) {
  const { tiles, rowsOf, selected, onSelect, nameOf, onArrange, onChange, actionsOf, children } = props;
  const [holder, width] = useWidth<HTMLDivElement>();
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const scroll = useEdgeScroll(holder);
  const { compactor, begin, finish } = useArranger();
  const places = placesOf(
    tiles.map(({ item }) => item),
    rowsOf,
  );
  const wide = width >= WIDE;
  const coarse = useMedia("(pointer: coarse)");

  const start = (item: LayoutItem | null, resize: boolean) => {
    begin({ at: tiles.findIndex(({ id }) => id === item?.i), places, resize });
    setBusy(true);
    scroll.start();
  };
  const end = (layout: Layout) => {
    finish();
    setBusy(false);
    scroll.stop();
    const found = new Map(layout.map((item) => [item.i, placeOf(item)]));
    const next = tiles.map(({ id }, index) => found.get(id) ?? (places[index] as Place));
    const changed = next.some(({ x, y, width, height }, index) => {
      const place = places[index] as Place;
      return x !== place.x || y !== place.y || width !== place.width || height !== place.height;
    });
    if (changed) onArrange(next);
  };
  const press = (index: number, event: KeyboardEvent) => {
    const next = nudge(tiles, places, index, event.key, event.shiftKey);
    if (!event.key.startsWith("Arrow")) return;
    // The page would scroll, also where the tile cannot go any further.
    event.preventDefault();
    if (!next) return;
    onArrange(next, `keys ${tiles[index]?.id}`);
    const tile = event.currentTarget.closest("[data-tile]");
    // Once it has arrived, because it takes a moment to get there.
    setTimeout(() => tile?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 250);
    const { x, y, width, height } = next[index] as Place;
    setSaid(t`Column ${x + 1}, row ${y + 1}, ${width} columns wide, ${height} rows high`);
  };

  const shown = tiles.map((tile, index) => {
    const { id, item } = tile;
    const chosen = selected === id;
    return (
      <div
        key={id}
        data-tile={id}
        className={cn(
          "group/tile min-w-0 rounded-xl outline-2 outline-offset-2 outline-transparent hover:outline-ring/50",
          chosen && "outline-ring! z-10",
          wide && "cursor-grab active:cursor-grabbing",
        )}
        // Also after a drag, so that the tile that somebody moved is the chosen one.
        onPointerUp={(event) => {
          const { currentTarget, target } = event;
          onSelect(id);
          // One click is enough to write in a text.
          if (!chosen && target instanceof Element && !target.closest("button, input"))
            requestAnimationFrame(() => currentTarget.querySelector("textarea")?.focus());
        }}
        // The keyboard comes to a tile through its tools.
        onFocus={(event) => event.target.matches("button, input, textarea") && onSelect(id)}
      >
        {children(tile, { selected: chosen, onChange: (...change) => onChange(id, ...change) })}
        <div
          className={cn(
            "tile-tools absolute -top-4 right-2 z-20 opacity-0 group-focus-within/tile:opacity-100 group-hover/tile:opacity-100 pointer-coarse:opacity-100",
            chosen && "opacity-100",
            busy && "opacity-0!",
          )}
        >
          <TileTools
            item={item}
            place={places[index] as Place}
            name={nameOf(tile)}
            movable={wide}
            actions={actionsOf(tile, places)}
            onKey={(event) => press(index, event)}
          />
        </div>
      </div>
    );
  });

  return (
    <div
      ref={holder}
      data-canvas
      className="@container min-w-0"
      onPointerUp={(event) => {
        const target = event.target as Element;
        // A menu of a tile is elsewhere on the page, but its events arrive here too.
        if (event.currentTarget.contains(target) && !target.closest("[data-tile]")) onSelect(null);
      }}
    >
      {wide ? (
        <GridLayout
          width={width}
          className={cn("report-canvas min-h-64", busy && "report-canvas-busy")}
          layout={tiles.map(({ id, item }, index) => {
            const { x, y, width, height } = places[index] as Place;
            const least = leastOf(item);
            return { i: id, x, y, w: width, h: height, minW: least.width, minH: Math.min(least.height, height) };
          })}
          gridConfig={{ cols: COLUMNS, rowHeight: ROW, margin: [GAP, GAP], containerPadding: [0, 0] }}
          dragConfig={{
            // A finger on a tile scrolls the page.
            ...(coarse ? { handle: ".tile-grip" } : {}),
            cancel: "input, textarea, a, .tile-tools button:not(.tile-grip)",
            // Text on the page is no part of what is dragged.
            enableUserSelectHack: false,
          }}
          resizeConfig={{ handles: HANDLES, enableUserSelectHack: false }}
          compactor={compactor}
          onDragStart={(_, item) => start(item, false)}
          onDragStop={end}
          onResizeStart={(_, item) => start(item, true)}
          onResizeStop={end}
        >
          {shown}
        </GridLayout>
      ) : (
        <div className="grid gap-6 *:relative">{shown}</div>
      )}
      <p className="sr-only" aria-live="polite">
        {said}
      </p>
    </div>
  );
}
