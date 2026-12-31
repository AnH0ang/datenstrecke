import { createFileRoute } from "@tanstack/react-router";

import { FlowEditorPage, type FlowSearch } from "@/pages/flow-editor";

const text = (value: unknown) => (typeof value === "string" && value ? value : undefined);

export const Route = createFileRoute("/_app/projects/$project/")({
  validateSearch: (search): FlowSearch => {
    const found: FlowSearch = {};
    const [flow, node, q, state, color, tab] = [
      text(search.flow),
      text(search.node),
      text(search.q),
      text(search.state),
      text(search.color),
      text(search.tab),
    ];
    if (flow) found.flow = flow;
    if (node) found.node = node;
    if (q) found.q = q;
    if (state) found.state = state;
    if (color) found.color = color;
    if (tab) found.tab = tab;
    if (search.yaml === true) found.yaml = true;
    return found;
  },
  component: FlowEditorPage,
});
