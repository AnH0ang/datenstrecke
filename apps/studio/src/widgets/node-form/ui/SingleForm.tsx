import { useMemo } from "react";

import { DATA, type FlowNode, singleField, singleOp, singleSet, useFlowDocument } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";

import { useColumnsOf } from "../model/context";
import { useVariables } from "../model/variables";
import { OpForm } from "./OpForm";

/** Fields that every transform has. Their errors are shown at their own controls. */
const ELSEWHERE = /^(inputs|outputs|description|group|rebuild|enabled|pool|timeout|retries)\b/;

/** The settings of a transform that is one op, in the form that the op has in the query builder. */
export function SingleForm({
  node,
  errors,
  disabled,
}: {
  node: FlowNode;
  errors: Diagnostic[];
  disabled?: boolean | undefined;
}) {
  const edit = useFlowDocument((state) => state.edit);
  const columnsOf = useColumnsOf();
  const variables = useVariables();
  const op = useMemo(() => singleOp(node), [node]);
  const wired = (slots: FlowNode["inputs"]) =>
    Object.fromEntries(slots.flatMap((slot) => (slot.data ? [[slot.port, slot.data]] : [])));
  const ports = wired(node.inputs);
  return (
    <OpForm
      single
      op={op}
      columns={columnsOf(ports[DATA])}
      errors={errors
        .filter((item) => !ELSEWHERE.test(item.field))
        .map((item) => ({ ...item, field: singleField(node.type, item.field) }))}
      variables={variables}
      ports={ports}
      onWire={(data) => data}
      outputs={wired(node.outputs)}
      // What its columns hold is what the dataset in front of it holds.
      sample={{ node: ports[DATA] ?? "", ops: null, key: "" }}
      disabled={disabled}
      onChange={(next) => edit((files) => singleSet(files, node.name, next), `${node.name}.settings`)}
    />
  );
}
