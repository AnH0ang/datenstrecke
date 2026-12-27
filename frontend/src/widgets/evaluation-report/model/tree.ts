/** Where the nodes of a tree stand: one column per level, and every leaf on a line of its own. */
import type { Branch } from "./report";

export type Placed = Branch & { index: number; depth: number; line: number; path: string[] };

export function treePlace(nodes: Branch[]): { placed: Placed[]; lines: number; depth: number } {
  const children = new Map<number, number[]>();
  nodes.forEach((node, index) => {
    if (node.parent !== null) children.set(node.parent, [...(children.get(node.parent) ?? []), index]);
  });
  const placed: Placed[] = [];
  let lines = 0;
  const walk = (index: number, depth: number, above: string[]): number => {
    const node = nodes[index];
    if (!node) return 0;
    const path = node.rule ? [...above, node.rule] : above;
    const below = (children.get(index) ?? []).map((child) => walk(child, depth + 1, path));
    // A node stands in the middle of what is below it.
    const line = below.length ? ((below[0] ?? 0) + (below.at(-1) ?? 0)) / 2 : lines++;
    placed.push({ ...node, index, depth, line, path });
    return line;
  };
  walk(0, 0, []);
  const ordered = placed.toSorted((a, b) => a.index - b.index);
  return { placed: ordered, lines, depth: Math.max(...ordered.map((node) => node.depth), 0) };
}
