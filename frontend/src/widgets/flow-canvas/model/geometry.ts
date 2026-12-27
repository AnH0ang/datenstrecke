import { GRID, type LayoutPort, type Size } from "@/shared/lib/layout";

import type { CanvasCard, CanvasPort } from "./types";

/** Every size is an even multiple of the grid, so that the edges of a card and the middle of each sit on it. */
export const DATA_SIZE: Size = { width: 200, height: 80 };
export const STUB_SIZE: Size = { width: 180, height: 60 };
export const TRANSFORM_WIDTH = 180;
/** The title of a transform, and one row for each port below it. */
export const HEAD = 40;
export const ROW = 20;
export const FOOT = 20;

export const NOTE_WIDTH = 240;
/** The height of a line of a note, and how many characters fit on it. A few less than do, so that no text is cut off. */
export const LINE = 20;
const [FITTING, MOST_LINES] = [29, 14];

/** The lines of a note, broken where the page is about to break them. */
export const noteLines = (text: string): string[] =>
  text
    .trimEnd()
    .split("\n")
    .flatMap((paragraph) => {
      const lines = [""];
      for (const word of paragraph.split(" ")) {
        const last = lines.at(-1)!;
        if (last && last.length + 1 + word.length > FITTING) lines.push(word);
        else lines[lines.length - 1] = last ? `${last} ${word}` : word;
      }
      // A word that is longer than a line, such as an address, goes over several.
      return lines.flatMap((line) => line.match(new RegExp(`.{1,${FITTING}}`, "g")) ?? [""]);
    });

/** A note is as high as its text. A long one scrolls. */
export const noteSize = (text: string): Size => ({
  width: NOTE_WIDTH,
  height: Math.min(Math.max(noteLines(text).length, 2), MOST_LINES) * LINE + LINE,
});

/** What the canvas hands over for a wire that ends on a transform itself, not on one of its ports. */
export const BODY = "*";
export const IN = "in";
export const OUT = "out";

const plain = (ports: CanvasPort[] | undefined) =>
  !ports?.length || (ports.length === 1 && ports[0]?.port === "data" && ports[0].wired);

/** A transform that only takes `data` and gives `data` says so with its shape. Any other lists its ports. */
export const hasRows = (card: CanvasCard) =>
  card.role === "transform" && card.look === undefined && !(plain(card.inputs) && plain(card.outputs));

export const rowsOf = (card: CanvasCard) => Math.max(card.inputs?.length ?? 0, card.outputs?.length ?? 0);

export function sizeOf(card: CanvasCard): Size {
  if (card.look === "stub") return STUB_SIZE;
  if (card.role === "dataset" || card.look === "box") return DATA_SIZE;
  return { width: TRANSFORM_WIDTH, height: hasRows(card) ? HEAD + rowsOf(card) * ROW + FOOT : HEAD + FOOT };
}

/**
 * Where the handles of a card are, as the distance from the start of their side. A transform with rows has each
 * handle beside its row. Laid out downwards, the handles spread over the top and the bottom edge. Each is on the
 * grid, so that a wire between two cards on the grid can be straight.
 */
export function handlesOf(card: CanvasCard, vertical: boolean): { inputs: LayoutPort[]; outputs: LayoutPort[] } {
  const { width, height } = sizeOf(card);
  const side = vertical ? width : height;
  if (card.role === "dataset" || card.look !== undefined)
    return { inputs: [{ id: IN, at: side / 2 }], outputs: [{ id: OUT, at: side / 2 }] };
  const spread = (ports: CanvasPort[]): LayoutPort[] =>
    ports.map((port, index) => ({
      id: port.port,
      at: vertical
        ? Math.round((width * (index + 1)) / (ports.length + 1) / GRID) * GRID
        : hasRows(card)
          ? HEAD + index * ROW + ROW / 2
          : height / 2,
    }));
  return { inputs: spread(card.inputs ?? []), outputs: spread(card.outputs ?? []) };
}
