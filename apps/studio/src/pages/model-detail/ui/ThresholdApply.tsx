import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { WorkflowIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { type FlowNode, graphDerive, nodeSet, useFlowDocument } from "@/entities/flow";
import { flowFileListOptions } from "@/shared/api";
import { ActionButton } from "@/shared/kit";

/** The transforms that turn the probabilities of a model into predictions. */
const readers = (nodes: FlowNode[], model: string) =>
  nodes.filter(
    (node) =>
      (node.type === "predict" || node.type === "evaluate") &&
      node.role === "transform" &&
      node.inputs.some((slot) => slot.port === "model" && slot.data === model),
  );

/** Writes a threshold into the flow, as unsaved changes that can be looked at first. */
export function ThresholdApply({ model, threshold }: { model: string; threshold: number }) {
  const { project, env, branch, path, locked } = useEnvironment();
  const navigate = useNavigate();
  const { data } = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), enabled: !locked });
  const apply = () => {
    if (!data) return;
    const wanted = `${project}@${branch}`;
    // Unsaved changes of this branch stay. Those of another one are not here to be kept.
    if (useFlowDocument.getState().key !== wanted) useFlowDocument.getState().open(wanted, data.commit, data.files);
    const { files, edit } = useFlowDocument.getState();
    const found = readers(graphDerive(files).nodes, model);
    // A parameter is shared with other places, so it is changed where it is defined.
    const [bound, free] = [
      found.filter((node) => typeof node.value.threshold === "string"),
      found.filter((node) => typeof node.value.threshold !== "string"),
    ];
    edit((all) => free.reduce((result, node) => nodeSet(result, node.name, ["threshold"], threshold), all));
    const names = (nodes: FlowNode[]) => nodes.map((node) => node.name).join(", ");
    if (free.length) {
      toast.success(t`Threshold ${threshold} is set in ${names(free)}`, { description: t`Save the flow to keep it.` });
      void navigate({ to: "/projects/$project", params: { project }, search: { env, node: free[0]?.name ?? "" } });
    }
    if (bound.length) {
      toast.info(t`${names(bound)} takes its threshold from a parameter`, {
        description: t`Change it under Settings, Parameters.`,
      });
    } else if (!free.length) toast.info(t`No predict or evaluate transform reads ${model} on ${branch}`);
  };
  return (
    <ActionButton size="sm" variant="outline" blocked={locked} disabled={!data && !locked} onClick={apply}>
      <WorkflowIcon /> <Trans>Use in the flow</Trans>
    </ActionButton>
  );
}
