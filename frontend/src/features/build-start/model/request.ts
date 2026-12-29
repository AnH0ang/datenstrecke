import { type Param, paramProblem } from "@/entities/flow";
import type { RunListOutput } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

/** `targets` are datasets, transforms or flow files. Without any, everything that is stale is built. */
export type BuildRequest = {
  targets: string[];
  title?: string;
  /** What an earlier run was started with. */
  settings?: { params: Record<string, unknown>; day: string; force: boolean };
};

/** The same build once more. A run knows its date, but not whether somebody chose it. */
export const requestAgain = (run: Pick<RunListOutput, "targets" | "params" | "run_date" | "force">): BuildRequest => ({
  targets: run.targets,
  settings: { params: run.params, day: run.run_date, force: run.force },
});

/** The values of an earlier run as texts for the fields, and those that the manifest has no fitting parameter for now. */
export function valuesFit(params: Record<string, Param>, values: Record<string, unknown> = {}) {
  const fitting: Record<string, string> = {};
  const left: string[] = [];
  for (const [name, value] of Object.entries(values)) {
    const type = params[name]?.type;
    // A trigger writes true as Python does.
    const text = type === "bool" ? textOf(value).toLowerCase() : textOf(value);
    if (type && !paramProblem(type, text)) fitting[name] = text;
    else left.push(`${name}=${textOf(value)}`);
  }
  return { fitting, left };
}
