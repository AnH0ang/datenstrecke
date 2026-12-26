import type { Tone } from "@/shared/kit";

export type CardTone = Tone;

/** What a card shows. The canvas knows nothing about where it comes from. */
export type CanvasCard = {
  id: string;
  title: string;
  type: string;
  /** The second line: type and one fact. */
  detail: string;
  /** The third line: the state in words. */
  state: string;
  tone: CardTone;
  /** Why it is in this state. */
  reason: string;
  checks?: { tone: CardTone; label: string } | undefined;
  /** Output names. One unnamed output is [""]. */
  outputs: string[];
  group?: string | undefined;
  /** A node of another flow, or a collapsed group. */
  look?: "stub" | "box" | undefined;
  dimmed?: boolean;
  error?: string | undefined;
  /** A colour of the current colour mode, as a chart token. */
  tint?: string | undefined;
};

export type CanvasEdge = {
  source: string;
  output: string;
  target: string;
  local: string;
  label?: string;
  active?: boolean;
};
