import type { ReactNode } from "react";

import type { NoteColor } from "@/entities/flow";
import type { Tone } from "@/shared/kit";
import type { Point } from "@/shared/lib/layout";

export type CardTone = Tone;

/** One port of a transform, as a row with a handle. */
export type CanvasPort = {
  port: string;
  /** What it takes or gives: `table`, `model` or `evaluation`. Null takes what the code asks for. */
  kind: string | null;
  /** Whether a dataset is wired to it. A port that needs one and has none is shown hollow. */
  wired: boolean;
  required: boolean;
};

/** What a card shows. The canvas knows nothing about where it comes from. */
export type CanvasCard = {
  id: string;
  /** A dataset is a square card that holds a result. A transform is a round block with ports. */
  role: "dataset" | "transform";
  title: string;
  /** What the icon and the colour stand for: the kind of a dataset, or the type of a transform. */
  type: string;
  /** The second line: one fact. */
  detail: string;
  /** The third line: the state in words. */
  state: string;
  tone: CardTone;
  /** Why it is in this state. */
  reason: string;
  checks?: { tone: CardTone; label: string } | undefined;
  /** Of a transform: its ports in the order of their rows. */
  inputs?: CanvasPort[] | undefined;
  outputs?: CanvasPort[] | undefined;
  /** Of a transform: whether a dataset that is dropped on it gets a new input. */
  more?: boolean | undefined;
  /** Of a dataset: whether a transform writes it, which gives it a handle on its near side. */
  written?: boolean | undefined;
  /** Of a dataset: no transform can read it, so nothing can be added after it. */
  closed?: boolean | undefined;
  /** Of a dataset: the connection it lives in, or the dataset of another project that it is. */
  place?: string | undefined;
  /** Of a dataset: it keeps no snapshot, so what reads it reads through it. */
  hollow?: boolean | undefined;
  /** The groups around it, from the outermost to its own. */
  groups?: string[] | undefined;
  /** A node of another flow, or a collapsed group. */
  look?: "stub" | "box" | undefined;
  /** No build runs it. */
  disabled?: boolean | undefined;
  /** How many nodes before and after it are hidden. */
  folded?: { before: number; after: number } | undefined;
  dimmed?: boolean;
  /** The assistant has just added or changed it. */
  touched?: boolean | undefined;
  error?: string | undefined;
  /** A colour of the current colour mode, as a chart token. */
  tint?: string | undefined;
};

/** A remark on the canvas. */
export type CanvasNote = {
  id: string;
  text: string;
  color: NoteColor;
  /** The card that it is about, which it stands beside until somebody moves it. */
  about?: string | undefined;
  groups?: string[] | undefined;
};

/** Which part of the graph is hidden, seen from a card. */
export type Side = "before" | "after";

/** A wire between a dataset and a port of a transform. */
export type CanvasEdge = {
  source: string;
  target: string;
  /** The port of the transform at one end of the wire. */
  port: string;
  /** `in` runs from a dataset into a transform, `out` from a transform to what it writes. */
  side: "in" | "out";
  /** What the wire carries. A model has its own line, so that it is told from rows at a glance. */
  kind?: string | null | undefined;
  active?: boolean;
};

/** A card that is about to be added. The canvas finds a place for it and shows the picker beside it. */
export type CanvasDraft = {
  /** The dataset that it reads. */
  from?: string | undefined;
  /** Where its input goes. Without it, the canvas puts the card behind its dataset, or in the middle of the view. */
  at?: Point | undefined;
  /** It goes onto the wire at this point, not behind a dataset. */
  onWire?: boolean | undefined;
  picker: ReactNode;
};
