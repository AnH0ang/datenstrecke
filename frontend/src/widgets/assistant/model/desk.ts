import type { QueryClient } from "@tanstack/react-query";

import { checkOptions, type Files, type FlowNode, graphDerive, overridesOf, useFlowDocument } from "@/entities/flow";

import type { CheckDraft } from "./checks";
import type { Proposal } from "./descriptions";
import type { TestDraft } from "./flow-tests";

/** What the model can propose. A person takes each of them, or leaves it out. */
export type Drafts = { descriptions: Proposal; checks: CheckDraft; tests: TestDraft };

/** What a tool works on. It is read when the tool runs, because the person goes on working meanwhile. */
export type Desk = {
  project: string;
  env: string;
  branch: string;
  /** The file of the flow that is open. Empty for all flows. */
  open: string;
  /** The same, or the file that new nodes go to while all flows are open. */
  flow: string;
  /** Whether the model may see rows, and the person as well. */
  seesRows: boolean;
  /** Whether the person lets it change something, and may do so here. */
  editing: boolean;
  client: QueryClient;
  /** Applies an edit, and remembers it as one of the answer. */
  edit: (change: (files: Files) => Files) => void;
  /** Asks the person whether code of the model may run. */
  allow: (codes: Code[]) => Promise<boolean>;
  /** Shows the person what the model proposes, and gives back what they took, with their changes. */
  review: <Kind extends keyof Drafts>(kind: Kind, items: Drafts[Kind][]) => Promise<Drafts[Kind][]>;
};

/** Python that the model wrote into a node. */
export type Code = { name: string; code: string };

export function documentOf({ project, branch }: Desk) {
  const found = useFlowDocument.getState();
  if (found.key !== `${project}@${branch}`) throw new Error("The person has left this branch, so nothing was done");
  return found;
}

export function nodeOf(desk: Desk, name: string, role: FlowNode["role"]): FlowNode {
  const node = graphDerive(documentOf(desk).files).byName[name];
  if (node?.role !== role) throw new Error(`There is no ${role} ${name}`);
  return node;
}

/** What the check says about some files, as they are on the screen or as they would be after an edit. */
export function checkedAs(desk: Desk, files: Files) {
  const address = { path: { project: desk.project }, query: { env: desk.env } };
  return desk.client.fetchQuery(checkOptions(address, overridesOf(documentOf(desk).base, files)));
}
