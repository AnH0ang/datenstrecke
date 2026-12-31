import { useRef, useState } from "react";

import { type Place, type Report, type ReportItem, tidy } from "@/entities/report";

import { arranged, type Draft, draftOf, type RowsOf, settled, textFit, type Tile, tileAdd } from "./draft";
import { historyPush, historyRedo, historyStart, historyUndo } from "./history";

/** An item without the settings that say nothing, so that it equals one that never had them. */
const filled = (item: ReportItem) =>
  Object.fromEntries(Object.entries(item).filter(([, value]) => value !== undefined)) as ReportItem;

/** A report while it is edited, with every change that can be made to it. Each one can be taken back. */
export function useDraft(report: Report, rowsOf: RowsOf) {
  const [history, setHistory] = useState(() => historyStart(draftOf(report)));
  const count = useRef(0);
  const { now: draft, past, future } = history;

  const set = (change: Partial<Draft>, about = "") =>
    setHistory((before) => historyPush(before, { ...before.now, ...change }, about));
  const tilesSet = (edit: (tiles: Tile[]) => Tile[], about = "") =>
    setHistory((before) => historyPush(before, { ...before.now, tiles: edit(before.now.tiles) }, about));

  /** Adds an item below another tile, or at the end, and gives its id. */
  const add = (item: ReportItem, after?: string): string => {
    const id = `new-${(count.current += 1)}`;
    tilesSet((tiles) => tileAdd(tiles, { id, item: filled(item) }, rowsOf, after));
    return id;
  };

  return {
    draft,
    changed: past.length > 0,
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    undo: () => setHistory(historyUndo),
    redo: () => setHistory(historyRedo),
    set,
    add,
    change: (id: string, change: Partial<ReportItem>, about = "") =>
      tilesSet(
        (tiles) =>
          settled(
            tiles.map((tile) => (tile.id === id ? { id, item: textFit(filled({ ...tile.item, ...change })) } : tile)),
          ),
        about && `${about} ${id}`,
      ),
    remove: (id: string) => tilesSet((tiles) => settled(tiles.filter((tile) => tile.id !== id))),
    arrange: (places: Place[], about = "") => tilesSet((tiles) => arranged(tiles, tidy(places)), about),
  };
}
