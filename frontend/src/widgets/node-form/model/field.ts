import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import type { FlowNode } from "@/entities/flow";
import { stepListOptions } from "@/shared/api";

import type { ColumnInfo } from "./context";
import type { Schema } from "./schema";

/** What a control of the form gets. */
export type FieldProps = {
  node: FlowNode;
  name: string;
  schema: Schema;
  value: unknown;
  set: (value: unknown) => void;
  columns: ColumnInfo[];
  disabled?: boolean | undefined;
  invalid: boolean;
  id: string;
};

/** The transforms that fit a model. */
export const TRAINING = new Set([
  "train",
  "train_auto",
  "train_python",
  "train_clusters",
  "train_anomalies",
  "train_forecast",
]);
/** The ones that compare algorithms, from a list with presets. */
export const COMPARING = new Set(["train_auto", "train_forecast"]);
/** The ones among them whose models learn without a target. */
export const UNLABELED = new Set(["train_clusters", "train_anomalies"]);

/** The Python functions that this transform can run: for a train_python transform the ones that fit an estimator. */
export function useSteps(node: FlowNode) {
  const { path, branch } = useEnvironment();
  const trains = node.type === "train_python";
  const enabled = trains || node.type === "python";
  const { data } = useQuery({ ...stepListOptions({ path, query: { ref: branch } }), enabled });
  const steps = data?.steps.filter((item) => item.trains === trains && !item.measures);
  return { steps, step: steps?.find((item) => item.function === node.value.function) };
}

/** The Python functions of the project that measure a model. */
export function useMeasures() {
  const { path, branch } = useEnvironment();
  const { data } = useQuery(stepListOptions({ path, query: { ref: branch } }));
  return data?.steps.filter((item) => item.measures) ?? [];
}
