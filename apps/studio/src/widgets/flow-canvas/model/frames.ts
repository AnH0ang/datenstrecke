import { frameAround } from "@/shared/lib/layout";

import type { Box } from "./draft";

export type FrameBox = Box & {
  group: string;
  /** The group around it. */
  around: string | undefined;
  /** 0 for a frame that is in no other one. */
  depth: number;
};

/**
 * A frame for every group, the outer ones first, so that the inner ones are drawn on them. A frame stands around its
 * members and around the frames in it, so it follows whatever is dragged. `groups` go from the outermost inwards.
 */
export function framesOf(items: { groups: string[]; box: Box }[]): FrameBox[] {
  const found = new Map<string, { around: string | undefined; depth: number; inside: Box[] }>();
  for (const { groups, box } of items)
    groups.forEach((group, depth) => {
      const frame = found.get(group) ?? { around: groups[depth - 1], depth, inside: [] };
      if (depth === groups.length - 1) frame.inside.push(box);
      found.set(group, frame);
    });
  const frames = [...found].toSorted(([, a], [, b]) => b.depth - a.depth);
  const drawn = frames.map(([group, { around, depth, inside }]): FrameBox => {
    const box = frameAround(inside);
    found.get(around ?? "")?.inside.push(box);
    return { group, around, depth, ...box };
  });
  return drawn.toReversed();
}
