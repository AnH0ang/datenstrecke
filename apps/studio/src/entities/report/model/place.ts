/** Where the items of a report stand. A page has twelve columns, and as many rows as it needs. */
import type { ReportItem, Width } from "./report";
import { listingRead } from "./table";

export const COLUMNS = 12;
/** The height of a row and the space between two of them, in pixels. Together, they are the 40 of the reference. */
export const ROW = 24;
export const GAP = 16;

/** Columns and rows of the grid, counted from 0. */
export type Place = { x: number; y: number; width: number; height: number };

const SPANS: Record<Width, number> = { quarter: 3, third: 4, half: 6, two_thirds: 8, full: 12 };
/** The smallest size in which an item can still be read. */
export const leastOf = (item: ReportItem) => ({
  width: 2,
  height: item.type === "text" ? 1 : item.kind === "figure" ? 2 : 4,
});

const whole = (value: unknown, least: number, most: number): value is number =>
  Number.isInteger(value) && Number(value) >= least && Number(value) <= most;

/** The place that a file gives an item. One that makes no sense counts as none, and the engine says why. */
export function placeRead({ place }: ReportItem): Place | null {
  if (typeof place !== "object" || place === null) return null;
  const { x, y, width, height } = place as Partial<Place>;
  return whole(x, 0, COLUMNS - 1) && whole(y, 0, 10_000) && whole(width, 1, COLUMNS - x) && whole(height, 1, 100)
    ? { x, y, width, height }
    : null;
}

/** How many columns an item takes that has no place of its own. */
const columnsOf = (item: ReportItem) => SPANS[(item.width ?? "") as Width] ?? (item.type === "text" ? 12 : 6);

/** How many rows it needs to show what is in it. `rows` are the ones that a table has, as far as that is known. */
export function heightOf(item: ReportItem, columns = columnsOf(item), rows?: number): number {
  const note = item.note ? 1 : 0;
  if (item.type === "text") {
    // About as many letters as fit beside each other. A longer text makes its row taller on the page.
    const letters = Math.min(columns * 11, 95);
    const lines = String(item.text ?? "")
      .trim()
      .split("\n")
      .reduce((sum, line) => sum + Math.max(Math.ceil(line.length / letters), line ? 1 : 0.5), 0);
    return Math.max(Math.ceil((lines * 26 + (item.title ? 32 : 0) + 24) / (ROW + GAP)), 1);
  }
  if (item.type === "table") {
    const { totals, subtotals } = listingRead(item);
    const lines = rows ?? Math.min(item.rows ?? 20, 20);
    const height = 124 + 33 * (lines + (totals.length ? 1 : 0) + (subtotals ? 2 : 0));
    return Math.min(Math.max(Math.ceil(height / (ROW + GAP)), 4), 16) + note;
  }
  if (item.kind === "figure") return (item.trend || Array.isArray(item.references) ? 5 : 4) + note;
  return 9 + note;
}

/**
 * The place of every item. What has none follows below the others, in the order of the file and as wide as it says.
 * What stands in one line then is equally high. `rowsOf` tells how many rows a table shows, once its numbers are there.
 */
export function placesOf(items: ReportItem[], rowsOf: (item: ReportItem) => number | undefined = () => undefined) {
  const places = items.map(placeRead);
  let y = Math.max(...places.map((place) => (place ? place.y + place.height : 0)), 0);
  let line: number[] = [];
  let x = 0;
  const lineEnd = () => {
    const height = Math.max(...line.map((index) => places[index]?.height ?? 0));
    for (const index of line) places[index] = { ...(places[index] as Place), height };
    [y, x, line] = [y + height, 0, []];
  };
  items.forEach((item, index) => {
    if (places[index]) return;
    const width = columnsOf(item);
    if (x + width > COLUMNS) lineEnd();
    places[index] = { x, y, width, height: heightOf(item, width, rowsOf(item)) };
    line.push(index);
    x += width;
  });
  if (line.length) lineEnd();
  return tidy(places as Place[]);
}

/**
 * Moves everything up as far as it goes, and what lies on something else below it. The order stays. Where two start in
 * the same row and want the same columns, the one at the index `first` gets them.
 */
export function tidy(places: Place[], first = -1): Place[] {
  /** The first free row of each column. */
  const free = Array.from({ length: COLUMNS }, () => 0);
  const order = [...places.keys()].toSorted((a, b) => {
    const [one, other] = [places[a] as Place, places[b] as Place];
    return one.y - other.y || Number(b === first) - Number(a === first) || one.x - other.x || a - b;
  });
  const result = [...places];
  for (const index of order) {
    const place = places[index] as Place;
    const y = Math.max(...free.slice(place.x, place.x + place.width));
    free.fill(y + place.height, place.x, place.x + place.width);
    result[index] = { ...place, y };
  }
  return result;
}

/** The highest place that is still free for something of this size, and of several the left one. */
export function roomFor({ width, height }: Pick<Place, "width" | "height">, places: Place[]): Place {
  const under = (x: number) =>
    Math.max(
      0,
      ...places
        .filter((place) => place.x < x + width && x < place.x + place.width)
        .map((place) => place.y + place.height),
    );
  const spots = Array.from({ length: COLUMNS - width + 1 }, (_, x) => ({ x, y: under(x), width, height }));
  return spots.toSorted(reading)[0] ?? { x: 0, y: 0, width, height };
}

/** The order in which people read a page: line by line. A phone, an e-mail and a screen reader follow it. */
export const reading = (a: Place, b: Place) => a.y - b.y || a.x - b.x;

/** An item with a place, which takes the role of its width. */
export function placed({ width: _, ...item }: ReportItem, place: Place): ReportItem {
  return { ...item, place } as ReportItem;
}
