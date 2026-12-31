/** Groups on the canvas. The field `group` holds a path: `sales/cleaning` is the group cleaning in the group sales. */
import { textOf } from "@/shared/lib/text";

import { nodeSet } from "./edits";
import type { Files, FlowNode } from "./graph";

/** A path as it is written to a file. Spaces beside a slash and a slash too many mean nothing. */
export const groupPath = (value: unknown): string =>
  textOf(value)
    .split("/")
    .map((name) => name.trim())
    .filter(Boolean)
    .join("/");

/**
 * The groups around each node, by the paths, from the outermost one to its own. One that holds nothing but a single
 * other group is left out: the two read as one, and a name from before that has a slash in it stays one frame.
 */
export function groupsAround(nodes: FlowNode[]): Map<string, string[]> {
  /** The names of the groups in each group. An empty one stands for a node. */
  const inside = new Map<string, Set<string>>();
  const paths = new Map(nodes.map((node) => [node.name, groupPath(node.value.group).split("/").filter(Boolean)]));
  const upTo = (names: string[], at: number) => names.slice(0, at + 1).join("/");
  for (const names of paths.values())
    names.forEach((_, at) => {
      const found = inside.get(upTo(names, at)) ?? new Set<string>();
      inside.set(upTo(names, at), found.add(names[at + 1] ?? ""));
    });
  const framed = (group: string) => inside.get(group)?.has("") || (inside.get(group)?.size ?? 0) > 1;
  return new Map([...paths].map(([node, names]) => [node, names.map((_, at) => upTo(names, at)).filter(framed)]));
}

/** What a group is called in the frame of the one around it. */
export const groupLabel = (group: string, around: string | undefined) =>
  around && group.startsWith(`${around}/`) ? group.slice(around.length + 1) : group;

/** A path after the group `from` got the path `to`. Any other one stays as it is. */
const pathMove = (path: string, from: string, to: string) =>
  path === from || path.startsWith(`${from}/`) ? groupPath(`${to}/${path.slice(from.length)}`) : path;

/** Another path for a group, with every group in it. Without one, its frame goes away and its members stay. */
export const groupMove = (files: Files, nodes: FlowNode[], from: string, to = ""): Files =>
  nodes.reduce((result, node) => {
    const path = groupPath(node.value.group);
    const next = pathMove(path, from, to);
    return next === path ? result : nodeSet(result, node.name, ["group"], next || undefined);
  }, files);

/** The collapsed groups after such a move. One that is merged into the group around it does not collapse that one. */
export const collapsedMove = (collapsed: string[], from: string, to = ""): string[] =>
  collapsed
    .filter((group) => group !== from || !`${from}/`.startsWith(to && `${to}/`))
    .map((group) => pathMove(group, from, to));
