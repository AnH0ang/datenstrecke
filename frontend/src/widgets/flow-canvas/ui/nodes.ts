import type { CardNode } from "./Card";
import type { DraftNode } from "./Draft";
import type { FrameNode } from "./Frame";

/** Everything that stands on the canvas. */
export type AnyNode = CardNode | DraftNode | FrameNode;
