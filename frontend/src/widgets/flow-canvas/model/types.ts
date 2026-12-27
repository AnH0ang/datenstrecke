import type { Tone } from "@/shared/kit";

export type CardTone = Tone;

/** One port of a transform, as a row with a handle. */
export type CanvasPort = {
  port: string;
  /** What it takes or gives: `dataset`, `model` or `evaluation`. Null takes what the code asks for. */
  kind: string | null;
  /** Whether a data node is wired to it. A port that needs one and has none is shown hollow. */
  wired: boolean;
  required: boolean;
};

/** What a card shows. The canvas knows nothing about where it comes from. */
export type CanvasCard = {
  id: string;
  /** A data node is a square card that holds a result. A transform is a round block with ports. */
  role: "data" | "transform";
  title: string;
  /** What the icon and the colour stand for: the kind of a data node, or the type of a transform. */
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
  /** Of a transform: whether a data node that is dropped on it gets a new input. */
  more?: boolean | undefined;
  /** Of a data node: whether a transform writes it, which gives it a handle on its near side. */
  written?: boolean | undefined;
  /** Of a data node: the connection it lives in. */
  place?: string | undefined;
  /** Of a data node: it keeps no snapshot, so what reads it reads through it. */
  hollow?: boolean | undefined;
  group?: string | undefined;
  /** A node of another flow, or a collapsed group. */
  look?: "stub" | "box" | undefined;
  dimmed?: boolean;
  error?: string | undefined;
  /** A colour of the current colour mode, as a chart token. */
  tint?: string | undefined;
};

/** A wire between a data node and a port of a transform. */
export type CanvasEdge = {
  source: string;
  target: string;
  /** The port of the transform at one end of the wire. */
  port: string;
  /** `in` runs from a data node into a transform, `out` from a transform to what it writes. */
  side: "in" | "out";
  /** What the wire carries. A model has its own line, so that it is told from rows at a glance. */
  kind?: string | null | undefined;
  active?: boolean;
};
