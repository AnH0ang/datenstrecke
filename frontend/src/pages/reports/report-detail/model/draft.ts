/** A report while it is edited. Its items have a name here, because they change, move, and can look the same. */
import {
  COLUMNS,
  heightOf,
  itemsSet,
  leastOf,
  type Place,
  placed,
  placeRead,
  placesOf,
  reading,
  type Report,
  type ReportItem,
  reportSet,
  roomFor,
  tidy,
} from "@/entities/report";

export type Tile = { id: string; item: ReportItem };
export type Draft = Omit<Report, "items"> & { tiles: Tile[] };
/** How many rows a table shows, once its numbers are there. */
export type RowsOf = (item: ReportItem) => number | undefined;

export const draftOf = ({ items, ...head }: Report): Draft => ({
  ...head,
  tiles: items.map((item, index) => ({ id: `saved-${index}`, item })),
});

export const itemsOf = (draft: Draft) => draft.tiles.map((tile) => tile.item);

/** The tiles at these places, in the order in which people read them. */
export const arranged = (tiles: Tile[], places: Place[]): Tile[] =>
  tiles
    .map((tile, index) => ({ ...tile, place: places[index] as Place }))
    .toSorted((a, b) => reading(a.place, b.place))
    .map(({ id, item, place }) => ({ id, item: placed(item, place) }));

const overlaps = (a: Place, b: Place) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;

/**
 * The tiles with one more: below the tile `after`, or where there is room. What stood there gives way. From then on,
 * every tile has a place, because a page of which one part flows would look different after the next change.
 */
export function tileAdd(tiles: Tile[], tile: Tile, rowsOf: RowsOf, after?: string): Tile[] {
  const places = placesOf(
    tiles.map(({ item }) => item),
    rowsOf,
  );
  // One that was copied is as large as its original.
  const [flowing] = placesOf([tile.item], rowsOf) as [Place];
  const above = places[tiles.findIndex(({ id }) => id === after)];
  if (!above) return arranged([...tiles, tile], tidy([...places, roomFor(flowing, places)]));
  const place = { ...flowing, x: Math.min(above.x, COLUMNS - flowing.width), y: above.y + above.height };
  const lower = places.map((other) => (other.y >= place.y ? { ...other, y: other.y + place.height } : other));
  return arranged([...tiles, tile], tidy([...lower, place]));
}

const middle = (place: Place) => place.x + place.width / 2;

/**
 * The places while the tile at an index is dragged to `target`. In its own row, it trades places with its neighbors.
 * Elsewhere, it goes above or below another tile once it has passed the middle of it.
 */
export function moved(places: Place[], at: number, target: Place): Place[] {
  const old = places[at] as Place;
  const others = places.filter((_, index) => index !== at);
  const row = others.filter((other) => other.y === old.y);
  const level = { ...target, y: old.y };
  if (Math.abs(target.y - old.y) < old.height / 2 && row.some((other) => overlaps(other, level))) {
    // Its front edge counts, so nobody has to push it all the way.
    const passed = (other: Place) =>
      target.x < old.x ? middle(other) <= target.x : middle(other) < target.x + target.width;
    const neighbors = row.toSorted(reading);
    const order = neighbors.toSpliced(neighbors.filter(passed).length, 0, level);
    let x = Math.min(old.x, ...row.map((other) => other.x));
    const next = new Map<Place, Place>();
    for (const place of order) {
      next.set(place, { ...place, x });
      x += place.width;
    }
    return tidy(
      places.map((place, index) => next.get(index === at ? level : place) ?? place),
      at,
    );
  }
  const down = target.y > old.y;
  const below = target.y + target.height;
  let { y } = target;
  for (const other of others.toSorted(reading)) {
    if (!overlaps({ ...other, y: 0, height: 1 }, { ...target, y: 0, height: 1 })) continue;
    const half = other.y + other.height / 2;
    if (down ? below > half : target.y >= half) y = Math.max(y, other.y + other.height);
    else y = Math.min(y, other.y);
  }
  return tidy(places.with(at, { ...target, y }), at);
}

const STEPS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

/**
 * What an arrow key does to the tile at an index: it moves the tile by a column, or above or below its neighbor, or
 * makes it larger or smaller. Null for another key, and where there is no way.
 */
export function nudge(tiles: Tile[], places: Place[], at: number, key: string, resize: boolean): Place[] | null {
  const [step, place, tile] = [STEPS[key], places[at], tiles[at]];
  if (!step || !place || !tile) return null;
  const [right, down] = step;
  const set = (next: Place) => tidy(places.with(at, next), at);
  if (resize) {
    const next = { ...place, width: place.width + right, height: place.height + down };
    const least = leastOf(tile.item);
    const fits = next.x + next.width <= COLUMNS && next.width >= least.width && next.height >= least.height;
    return fits ? set(next) : null;
  }
  if (right)
    return place.x + right >= 0 && place.x + right + place.width <= COLUMNS
      ? set({ ...place, x: place.x + right })
      : null;
  // A page has no gaps, so a single row up or down would change nothing.
  const column = places.filter(
    (other, index) => index !== at && other.x < place.x + place.width && place.x < other.x + other.width,
  );
  const above = column.filter((other) => other.y < place.y).toSorted((a, b) => b.y - a.y)[0];
  const below = column.filter((other) => other.y > place.y).toSorted((a, b) => a.y - b.y)[0];
  if (down < 0) return above ? set({ ...place, y: above.y }) : null;
  return below ? set({ ...place, y: below.y + below.height }) : null;
}

/** A tile whose text got longer needs more room. One that somebody made larger stays as it is. */
export function textFit(item: ReportItem): ReportItem {
  const place = placeRead(item);
  if (item.type !== "text" || !place) return item;
  const height = heightOf(item, place.width);
  return height > place.height ? { ...item, place: { ...place, height } } : item;
}

/** Closes the gaps after a tile changed or went away. A page of which nothing has a place yet goes on to flow. */
export function settled(tiles: Tile[]): Tile[] {
  const places = tiles.map(({ item }) => placeRead(item));
  return places.every((place) => place !== null) ? arranged(tiles, tidy(places)) : tiles;
}

/** The text of the file with what the draft says. `saved` is the report as the file had it. */
export function draftWrite(text: string, { tiles, filters, ...head }: Draft, saved: Report): string {
  const before = new Map(draftOf(saved).tiles.map(({ id, item }) => [id, item]));
  const chosen = filters
    .filter(({ column }) => column)
    .map(({ column, label }) => (label?.trim() ? { column, label: label.trim() } : { column }));
  return itemsSet(
    reportSet(text, {
      ...head,
      title: head.title.trim(),
      description: head.description.trim(),
      filters: chosen,
    }),
    tiles.map(({ item }) => item),
    tiles.map(({ id }) => before.get(id)),
  );
}
