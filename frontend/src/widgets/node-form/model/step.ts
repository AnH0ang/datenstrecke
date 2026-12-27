import { createContext, useContext } from "react";

import type { ColumnInfo } from "./context";
import type { useSample } from "../ui/SamplePicker";

/** What the controls of a step need to know about the place where it stands. */
export type Step = {
  /** The columns before the step. */
  columns: ColumnInfo[];
  /** Names that an expression may use as ${…}. */
  variables: string[];
  /** The inputs of the transform: port to dataset. A join reads one of them. */
  ports: Record<string, string>;
  /** Makes a dataset an input of the transform and returns its port. */
  onWire: (data: string) => string;
  /** The outputs of the transform: port to dataset. */
  outputs: Record<string, string>;
  /** Where values of a column are looked up: a dataset, or a transform and how many of its ops come before this one. */
  sample: { node: string; ops: number | null; key: string; request?: ReturnType<typeof useSample>["request"] };
  /** Whether the step is a transform of its own. Its ports are wired like the ones of any other transform. */
  single: boolean;
  disabled: boolean;
};

const StepContext = createContext<Step | null>(null);
export const StepProvider = StepContext.Provider;

export function useStep(): Step {
  const step = useContext(StepContext);
  if (!step) throw new Error("The controls of a step stand inside a StepProvider");
  return step;
}
