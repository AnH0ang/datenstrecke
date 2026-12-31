import { plural } from "@lingui/core/macro";

import { type Files, type FlowNode, graphDerive } from "@/entities/flow";
import { word } from "@/shared/i18n";

export type Change = { name: string; kind: "added" | "changed" | "removed"; about: string };

/** What a node is, apart from the comments and the layout of its text. */
const meaningOf = (node: FlowNode) => JSON.stringify([node.type, node.value]);

function aboutOf(node: FlowNode): string {
  if (node.role === "dataset") return word(node.kind || "dataset");
  const steps = Array.isArray(node.value.ops) ? node.value.ops.length : 0;
  return steps ? `${node.type}, ${plural(steps, { one: "# step", other: "# steps" })}` : node.type;
}

/** The nodes that differ between two states of the files. */
export function changesOf(before: Files, after: Files): Change[] {
  const [old, now] = [graphDerive(before), graphDerive(after)];
  const changes: Change[] = [];
  for (const node of now.nodes) {
    const known = old.byName[node.name];
    if (known && meaningOf(known) === meaningOf(node)) continue;
    changes.push({ name: node.name, kind: known ? "changed" : "added", about: aboutOf(node) });
  }
  for (const node of old.nodes)
    if (!now.byName[node.name]) changes.push({ name: node.name, kind: "removed", about: aboutOf(node) });
  return changes;
}
