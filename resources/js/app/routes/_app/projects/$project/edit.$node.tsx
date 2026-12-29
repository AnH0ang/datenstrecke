import { createFileRoute } from "@tanstack/react-router";

import { NodeEditorPage } from "@/pages/node-editor";

export const Route = createFileRoute("/_app/projects/$project/edit/$node")({
  validateSearch: (search): { step?: number } => (typeof search.step === "number" ? { step: search.step } : {}),
  component: NodeEditorPage,
});
