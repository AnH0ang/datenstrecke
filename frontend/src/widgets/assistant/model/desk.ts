import type { QueryClient } from "@tanstack/react-query";

import { type Files, useFlowDocument } from "@/entities/flow";

import type { Proposal } from "./descriptions";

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
  client: QueryClient;
  /** Applies an edit, and remembers it as one of the answer. */
  edit: (change: (files: Files) => Files) => void;
  /** Asks the person whether code of the model may run. */
  allow: (codes: Code[]) => Promise<boolean>;
  /** Shows the person descriptions of the model, and gives back those that they took, with their changes. */
  review: (proposals: Proposal[]) => Promise<Proposal[]>;
};

/** Python that the model wrote into a node. */
export type Code = { name: string; code: string };

export function documentOf({ project, branch }: Desk) {
  const found = useFlowDocument.getState();
  if (found.key !== `${project}@${branch}`) throw new Error("The person has left this branch, so nothing was done");
  return found;
}
